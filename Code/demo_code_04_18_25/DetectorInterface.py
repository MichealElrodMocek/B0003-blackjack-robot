import cv2
import numpy as np
import os
import math
from collections import defaultdict
import subprocess

# Constants for output card size and region sizes (pixels)
CARD_WIDTH = 500
CARD_HEIGHT = 700
RANK_WIDTH = 80
RANK_HEIGHT = 114
IMAGE_WIDTH = 640
IMAGE_HEIGHT = 480

CARD_WIDTH_INCHES = 2.5
CARD_HEIGHT_INCHES = 3.5
INCHES_PER_ROTATION = 1.5748

RANKS_PATH = 'training_images/ranks/'

class BlackjackCardDetector():
    def __init__(self):
        self.orb = None
        self.bf = None
        self.templates = None
        self.cap = None
        
    def connect(self, camera_id = 0):
        try:
            # Start video capture from USB camera
            self.cap = cv2.VideoCapture(camera_id)

            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, IMAGE_WIDTH)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, IMAGE_HEIGHT)

            # Set fixed manual focus to 79 (102 for pedastal)
            subprocess.run(["v4l2-ctl", "-d", "/dev/video0", "--set-ctrl", "focus_automatic_continuous=0"])
            subprocess.run(["v4l2-ctl", "-d", "/dev/video0", "--set-ctrl", "focus_absolute=79"])

            # Set a fixed exposure value (tune this based on your lighting setup)
            subprocess.call(['v4l2-ctl', '-d', '/dev/video0', '-c', 'auto_exposure=1'])
            subprocess.call(['v4l2-ctl', '-d', '/dev/video0', '-c', 'exposure_time_absolute=100'])
            print(f"Connected to camera {camera_id}")
            
            self.orb, self.bf, self.templates = initialize_orb_templates()
            
            return True
        except Exception as e:
            print(f"Failed to connect to camera_id {camera_id}: {e}")
            return False
        
    def close(self):
        self.cap.release()
        cv2.destroyAllWindows()
        
    def get_card(self, debug = False):
        match_result = None
        while match_result is None:
            ret, frame = self.cap.read()
            if not ret:
                break
            
            # Image cleanup operations
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            _, thresh = cv2.threshold(blurred, 200, 255, cv2.THRESH_BINARY)

            # Morphological closing to fill internal details
            kernel = np.ones((25, 25), np.uint8)
            closed = cv2.morphologyEx(thresh.copy(), cv2.MORPH_CLOSE, kernel)

            preview = frame.copy()

            # Find, sort, and extend lines outward
            lsd = cv2.createLineSegmentDetector()
            lines = lsd.detect(closed)[0]
            extended_lines = []
            
            if lines is None:
                cv2.imshow("Preview", frame)
                continue
            
            for line in lines:
                x1, y1, x2, y2 = line[0]
                length = math.hypot(x2 - x1, y2 - y1)
                if length < 150 or length > 500: continue
                angle = math.atan2(y2 - y1, x2 - x1)
                x1_ext = int(x1 - math.cos(angle) * 50)
                y1_ext = int(y1 - math.sin(angle) * 50)
                x2_ext = int(x2 + math.cos(angle) * 50)
                y2_ext = int(y2 + math.sin(angle) * 50)
                extended_lines.append((x1_ext, y1_ext, x2_ext, y2_ext))
                        
            if len(extended_lines) < 4:
                cv2.imshow("Preview", frame)
                continue

            # Find intersections
            pts = []
            for i in range(len(extended_lines)):
                for j in range(i + 1, len(extended_lines)):
                    pt = line_intersection(extended_lines[i], extended_lines[j])
                    if pt is not None:
                        if 0 <= pt[0] < IMAGE_WIDTH and 0 <= pt[1] < IMAGE_HEIGHT:
                            pts.append(pt)

            if len(pts) < 4:
                cv2.imshow("Preview", frame)
                continue
            
            # Convert to array
            pts = np.array(pts, dtype="float32")
            
            # Order the points: top-left, top-right, bottom-right, bottom-left
            s = pts.sum(axis=1)
            diff = np.diff(pts, axis=1)
            
            ordered = np.zeros((4, 2), dtype="float32")
            
            ordered[0] = pts[np.argmin(s)]
            ordered[2] = pts[np.argmax(s)]
            ordered[1] = pts[np.argmin(diff)]
            ordered[3] = pts[np.argmax(diff)]

            cv2.polylines(preview, [np.int32(ordered)], isClosed=True, color=(0, 0, 255), thickness=2)
            cv2.imshow("Preview", preview)

            # Perspective transform
            dst = np.array([
                [0, 0],
                [CARD_WIDTH - 1, 0],
                [CARD_WIDTH - 1, CARD_HEIGHT - 1],
                [0, CARD_HEIGHT - 1]
            ], dtype="float32")

            M = cv2.getPerspectiveTransform(ordered, dst)
            warped = cv2.warpPerspective(frame, M, (CARD_WIDTH, CARD_HEIGHT))
            
            # Extract the rank and suit
            rank_crop = warped[5:RANK_HEIGHT, 5:RANK_WIDTH]
            
            # Perform ORB matching
            match_result = match_corner_to_templates(rank_crop, self.orb, self.bf, self.templates)
            
            if match_result is None:
                cv2.imshow("Preview", preview)
                continue
            
            # 1. Your detected corners (clockwise from top-left)
            ordered = np.array(ordered, dtype='float32')  # shape: (4, 2)

            # 2. Real-world card coordinates in inches (top-left, top-right, bottom-right, bottom-left)
            real_world_pts = np.array([
                [0, 0],
                [CARD_WIDTH_INCHES, 0],
                [CARD_WIDTH_INCHES, CARD_HEIGHT_INCHES],
                [0, CARD_HEIGHT_INCHES]
            ], dtype='float32')

            # 3. Compute homography: real-world inches → image pixels
            H = cv2.getPerspectiveTransform(real_world_pts, ordered)

            # 4. Invert homography: image pixels → real-world inches
            H_inv = np.linalg.inv(H)

            # 5. Define the point in image space to map (card center in pixels)
            card_center_px = np.mean(ordered, axis=0).reshape(1, 1, 2)

            # 6. Transform to real-world inches
            card_center_inch = cv2.perspectiveTransform(card_center_px, H_inv)[0][0]

            # Optional: Recenter coordinate system about image center
            frame_center_px = np.array([frame.shape[1] / 2, frame.shape[0] / 2], dtype='float32').reshape(1, 1, 2)
            frame_center_inch = cv2.perspectiveTransform(frame_center_px, H_inv)[0][0]

            # Position relative to image center (in inches)
            relative_position_inch = card_center_inch - frame_center_inch
            
            relative_position_rot = relative_position_inch / INCHES_PER_ROTATION

            # 7. Rotation angle of the card
            dx, dy = ordered[1] - ordered[0]
            angle = math.degrees(math.atan2(dy, dx))

            # Final result
            center = tuple(np.round(relative_position_rot, 3))
            center = (center[0], -center[1])

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
        
        if debug:
            print(f"Rank, offset, angle: {match_result}, {center}, {angle}")
        
        try:
            return int(match_result), center, angle
        except ValueError:
            return match_result, center, angle

def initialize_orb_templates(template_folder = RANKS_PATH, cap = 11, debug = False):
    orb = cv2.ORB_create(nfeatures=2000)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)

    templates = {}
    counts = defaultdict(int)
    
    for filename in os.listdir(template_folder):
        if not filename.lower().endswith(".png"):
            continue
        
        # Extract card type prefix (e.g., '7' from '7_0.png')
        card_type = filename.split('_')[0]
        if cap is not None and counts[card_type] >= cap:
            continue
        
        path = os.path.join(template_folder, filename)
        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        
        img = preprocess_image(img)

        kp, des = orb.detectAndCompute(img, None)
            
        num_kp  = len(kp) if kp is not None else 0
        num_des = des.shape[0] if des is not None else 0
        print(f"{filename} Loaded with {num_kp} keypoints")


        if debug:
            print(f"🔠 {filename}: {num_kp} keypoints")
            out = cv2.drawKeypoints(img, kp, None, color=(0,255,0), flags=0)
            cv2.imshow(f"{filename}", out)
            cv2.waitKey(0)
            cv2.destroyAllWindows()
            
        if des is not None:
            templates[filename] = (kp, des)
        
    return orb, bf, templates

def preprocess_image(img, scale_factor = 4, debug = False):
    if len(img.shape) == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            
    img = img.astype('uint8')
    
    # Scale up image
    img = cv2.resize(img, None, fx=scale_factor, fy=scale_factor, interpolation=cv2.INTER_CUBIC)

    # OTSU threshold for binarization
    _, img = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Morphological operations to clean small blobs
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    img = cv2.morphologyEx(img, cv2.MORPH_OPEN, kernel)
    
    if debug:
        cv2.imshow("Cleaned Corner", img)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    
    return img

def match_corner_to_templates(rank_img, orb, bf, templates, debug=False):
    # Preprocess & detect on the extracted corner
    rank_proc = preprocess_image(rank_img, debug=False)
    kp1, des1 = orb.detectAndCompute(rank_proc, None)

    if des1 is None or len(kp1) == 0:
        if debug:
            print("❌ No keypoints in extracted corner.")
        return None

    # Accumulator for each card ID
    match_totals = {}

    # First pass: accumulate per-variant debug and group counts
    for filename, data in templates.items():
        card_id = filename.split('_')[0]  # e.g. "A" from "A_0.png"
        kp2, des2 = data

        # Match & filter
        matches = bf.knnMatch(des1, des2, k=2)
        good = []
        for pair in matches:
            if len(pair) == 2:
                m, n = pair
                if m.distance < 0.60 * n.distance:
                    good.append(m)

        # Count & debug per-variant
        n_good = len(good)
        if debug:
            pct = (n_good / len(matches) * 100) if matches else 0
            print(f"🔍 {filename} match ratio:{pct:.4f}%")

        # Accumulate per-card
        match_totals.setdefault(card_id, 0)
        match_totals[card_id] += n_good

    # Second pass: print group totals & pick best
    best_card = None
    best_total = 0

    for card_id, total in match_totals.items():
        if total > best_total:
            best_total = total
            best_card = card_id
            
    # Confidence check:
    sorted_totals = sorted(match_totals.items(), key=lambda x: x[1], reverse=True)

    if len(sorted_totals) >= 2:
        top, second = sorted_totals[0][1], sorted_totals[1][1]
        if top < second * 1.3:
            if debug:
                print(f"\n⚠️ Top match not 30% better than second best ({top} vs {second}). Rejecting.")
            return None  # Not confident enough
    elif len(sorted_totals) == 1:
        if sorted_totals[0][1] < 100:
            if debug:
                print(f"\n⚠️ Only one possible match and too few good matches ({sorted_totals[0][1]}). Rejecting.")
            return None # Not confident enough

    return best_card

def line_intersection(line1, line2):
    """Finds intersection of two lines in (rho, theta) space."""
    x1, y1, x2, y2 = line1
    x3, y3, x4, y4 = line2
    A1, B1 = y2 - y1, x1 - x2
    C1 = A1 * x1 + B1 * y1
    A2, B2 = y4 - y3, x3 - x4
    C2 = A2 * x3 + B2 * y3
    det = A1 * B2 - A2 * B1
    if det == 0:
        return None
    x = (B2 * C1 - B1 * C2) / det
    y = (A1 * C2 - A2 * C1) / det
    return int(x), int(y)