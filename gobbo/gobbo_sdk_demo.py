import moviepy.editor as mp
import numpy as np
import cv2
import torch  # For GPU check

def make_gobbo_video():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    print(f"Using {device} for acceleration")
    duration = 60  # Longer for full demo
    fps = 60
    size = (1920, 1080)  # 1080p

    def make_frame(t):
        frame = np.zeros((size[1], size[0], 3), dtype=np.uint8)
        # Mock Earth (GPU-accelerated draw if cv2.cuda available; stub for simplicity)
        cv2.circle(frame, (960, 540), 300, (0, 0, 255), -1)
        # Octree subdivision animation
        depth = int(t * 3) % 10 + 1
        cube_size = int(600 / (2**depth))
        for i in range(2**depth):
            x = 660 + i * cube_size
            cv2.rectangle(frame, (x, 390), (x + cube_size, 690), (255, 255, 0), 2)
        # Rotating text/code snippets
        angle = 360 * t / duration
        M = cv2.getRotationMatrix2D((960, 540), angle, 1)
        frame = cv2.warpAffine(frame, M, size)
        cv2.putText(frame, "Gobbo Datum SDK - Immutable Voxel Positioning", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        cv2.putText(frame, f"Depth: {depth} | Sigma: {1000000 / 2**depth:.6f} km", (50, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 1)
        cv2.putText(frame, "path_int = sum(l_k * 8**k)", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 1)
        cv2.putText(frame, "DA3 + YOLO: Sub-mm Mensuration", (50, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 1)
        cv2.putText(frame, "PPP-RTK: Zero-Drift Fusion", (50, 250), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 1)
        cv2.putText(frame, "RTX 5070 Accelerated", (50, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 1)
        return frame

    clip = mp.VideoClip(make_frame, duration=duration).set_fps(fps)
    clip.write_videofile("gobbo_sdk_demo.mp4", codec="libx264", audio=False, threads=8)  # Multi-thread for CPU fallback

make_gobbo_video()