"""Run with python Source/tests/test_soma_public.py from the repository root."""
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Source' / 'Engine'))
import soma_motion as soma


class PublicBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = soma.catalog()
        cls.mapping = {role: 'target_' + role for role in soma.ROLES}

    def test_browser_and_windows_have_the_same_takes(self):
        bank = (ROOT / 'Preview' / 'motions.bin').read_bytes()
        self.assertEqual(bank[:4], b'MWM1')
        index = json.loads(bank[8:8 + struct.unpack_from('<I', bank, 4)[0]])
        self.assertEqual([(name, row['frames']) for name, row in self.rows.items()],
                         [(item['name'], item['frames']) for item in index])
        self.assertEqual(len(self.rows), 137)
        self.assertEqual(sum(row['frames'] for row in self.rows.values()), 17880)
        self.assertEqual(sum(row['in_place'] for row in self.rows.values()), 17)

    def test_read_all_takes(self):
        for name, row in self.rows.items():
            with self.subTest(name=name):
                roles, pts, rot, delta, t = soma.source(row, self.mapping)
                n = row['frames']
                self.assertEqual(roles, list(self.mapping.values()))
                self.assertEqual(pts.shape, (n + 1, 21, 3))
                self.assertEqual(rot.shape, (n + 1, 21, 3, 3))
                self.assertEqual(delta.shape, (n, 3))
                self.assertTrue(np.isfinite(delta).all() and np.isfinite(pts).all())
                np.testing.assert_array_equal(t, np.arange(n) / 30.)
                np.testing.assert_array_equal(rot[0], np.tile(np.eye(3), (21, 1, 1)))
                np.testing.assert_allclose(np.linalg.det(rot), 1., rtol=0., atol=1e-10)
                if row['in_place']:
                    original = self.rows[name.removesuffix('_InPlace')]
                    _, _, moving, travel, _ = soma.source(original, self.mapping)
                    np.testing.assert_array_equal(rot, moving)
                    np.testing.assert_array_equal(delta[:, 2], travel[:, 2])
                    np.testing.assert_array_equal(delta[:, :2], 0.)

    def test_windows_calibration_at_patrol_frame_43(self):
        # Frame zero in the rotation array is the additional calibration pose.
        names, _, rot, delta, _ = soma.source(self.rows['Patrol_Walk'], self.mapping)
        np.testing.assert_allclose(rot[43, names.index('target_spine'), 0],
                                   [.996980571, -.076703207, .012097935], atol=1e-8)
        np.testing.assert_allclose(rot[43, names.index('target_neck'), 0],
                                   [.995206038, -.092625971, -.031390637], atol=1e-8)
        np.testing.assert_allclose(delta[42], [.143286228, -2.176188320, -.023844242], atol=1e-8)

    def test_changed_bank_is_rejected(self):
        damaged = Mock(spec=Path)
        damaged.is_file.return_value = True
        damaged.read_bytes.return_value = soma.BANK.read_bytes()[:-1]
        with patch.object(soma, 'BANK', damaged):
            with self.assertRaisesRegex(ValueError, 'Unexpected motion bank'):
                soma.catalog()


if __name__ == '__main__':
    unittest.main()
