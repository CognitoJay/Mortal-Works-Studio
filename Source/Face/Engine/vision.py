"""Offline image evidence. Models see only in-memory renders from this process."""
from pathlib import Path
import numpy as np
from face_sdk import sha

MODEL=Path(__file__).resolve().parents[1]/'Models/face_landmarker.task'
DIGEST='64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff'
class Locator:
    def __init__(self,threshold=.36):
        if sha(MODEL)!=DIGEST:raise ValueError("The local landmark model failed verification.")
        import mediapipe as mp
        self.mp=mp
        vision=mp.tasks.vision
        self.model=vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=MODEL.read_bytes()),
            num_faces=3,min_face_detection_confidence=threshold,min_face_presence_confidence=threshold,
            output_face_blendshapes=False,output_facial_transformation_matrixes=True))
    def __enter__(self):return self
    def __exit__(self,*_):self.model.close()
    def observe(self,rgb):
        h,w=rgb.shape[:2]
        result=self.model.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB,data=np.ascontiguousarray(rgb)))
        return [(np.array([(p.x*w,p.y*h) for p in marks]),transform[:3,:3].astype(float))
                for marks,transform in zip(result.face_landmarks,result.facial_transformation_matrixes)]
    def find(self,rgb):
        return [uv for uv,basis in self.observe(rgb)]
