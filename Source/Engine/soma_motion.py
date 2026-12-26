"""Read the 30 Hz body tracks for the Windows R12 motion launcher.

MWM2 stores a little-endian uint32 index length after the magic, then a
padded JSON index. Each original take has XYZ root travel in rig space
(float64 metres) followed by 21 Y-up world rotation matrices per frame
(float32, row-major). In-place variants reuse the take's rotations and
vertical travel. The browser's MWM1 bank uses different spine and neck
joints and quantized local rotations, so the two formats are distinct.

Calibration follows NVIDIA Kimodo e1c219c99b4b94ba48be1fb6a1cbc64ecee4c954
somaskel77_standard_tpose.bvh (centimetres, Y up, model left is +X).
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
from scipy.spatial.transform import Rotation

from motion import BASIS


BANK = Path(__file__).resolve().parents[1] / 'Motion' / 'studio-r12.bin'
SHA256 = '3895cab6cc5787c410acbfb66f3258a03b3b90b00e7c0d39577298486a59a570'
# SOMA indices 0, 2, 3, 5, 6, 11–14, 67–70, 39–42, 72–75.
ROLES = ('pelvis', 'spine', 'chest', 'neck', 'head') + tuple(
    joint + side for side in ('.L', '.R')
    for joint in ('clavicle', 'upperarm', 'forearm', 'hand', 'thigh', 'shin', 'foot', 'toe')
)
FRAME_BYTES = 3 * 8 + len(ROLES) * 9 * 4


@lru_cache(maxsize=1)
def _bank(path):
    # Bind all selections in a single invocation to the same verified bytes.
    data = path.read_bytes()
    if data[:4] != b'MWM2' or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError(f'Unexpected motion bank. Restore {path.name} from the R12 release.')
    return data


def catalog():
    if not BANK.is_file():
        return {}
    data = _bank(BANK)
    offset = 8 + struct.unpack_from('<I', data, 4)[0]
    rows = {}
    for item in json.loads(data[8:offset]):
        variants = (False, True) if item['in_place'] else (False,)
        for stationary in variants:
            label = item['name'] + ('_InPlace' if stationary else '')
            title = label.replace('_InPlace', ' (in place)').replace('_', ' ')
            rows[label] = dict(title=title, category=item['category'], path=BANK,
                               sha256=SHA256, frames=item['frames'], offset=offset,
                               in_place=stationary)
        offset += item['frames'] * FRAME_BYTES
    if offset != len(data) or len(rows) != 137:
        raise ValueError('Invalid R12 motion index.')
    return rows


def source(entry, mapping):
    """Add the calibration pose before the first frame, outside the timeline."""
    data = _bank(entry['path'])
    count, offset = entry['frames'], entry['offset']
    travel = np.frombuffer(data, '<f8', count * 3, offset).reshape(count, 3).copy()
    if entry['in_place']:
        travel[:, :2] = 0
    names = [mapping[k] for k in ROLES]
    raw = np.frombuffer(data, '<f4', count * len(names) * 9, offset + travel.nbytes)
    # Project onto proper rotations before computing parent-relative deltas.
    xyz = Rotation.from_matrix(raw.astype('f8').reshape(-1, 3, 3)).as_matrix()
    rot = np.empty((count + 1, len(names), 3, 3))
    rot[0] = np.eye(3)
    rot[1:] = BASIS.T @ xyz.reshape(count, len(names), 3, 3) @ BASIS
    pts = np.zeros((count + 1, len(names), 3))
    for side, sign, arm, fore, thigh, shin in (
        ('.L', 1., .2874, .2709, .4322, .4216),
        ('.R', -1., .2874, .2713, .4336, .4212),
    ):
        for parent, child, axis in (
            ('upperarm', 'forearm', [sign * arm, 0., 0.]),
            ('forearm', 'hand', [sign * fore, 0., 0.]),
            ('thigh', 'shin', [0., .008, -thigh]),
            ('shin', 'foot', [0., .0348, -shin]),
        ):
            p, c = ROLES.index(parent + side), ROLES.index(child + side)
            pts[:, c] = pts[:, p] + rot[:, p] @ axis
    return names, pts, rot, travel, np.arange(count, dtype=float) / 30.
