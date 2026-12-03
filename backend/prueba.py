sudo apt update && sudo apt full-upgrade -y
sudo raspi-config
sudo apt install -y python3-opencv python3-picamera2 python3-numpy python3-sklearn
python3 -m venv --system-site-packages ~/asistencia
source ~/asistencia/bin/activate
pip install mediapipe==0.10.14
pip install "numpy==1.26.4"
mkdir -p ~/asistencia_proyecto && cd ~/asistencia_proyecto
wget -O face_landmarker.task https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task

from picamera2 import Picamera2
import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
 
opciones = vision.FaceLandmarkerOptions(
    base_options=mp_python.BaseOptions(model_asset_path="face_landmarker.task"),
    running_mode=vision.RunningMode.IMAGE,
    num_faces=1,
)
detector = vision.FaceLandmarker.create_from_options(opciones)
 
cam = Picamera2()
cam.configure(cam.create_preview_configuration(main={"size": (640, 480), "format": "RGB888"}))
cam.start()
 
frame = cam.capture_array()
cam.stop()
 
imagen = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame)
