"""One full-body dancer, one stationary camera. No sound is decoded."""
import json
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from .reference import probe_video


def clock(pts, duration, fps):
    """Select the closest video image at each tick of a uniform Blender timeline."""
    pts = np.asarray(pts)
    if not 1 <= fps <= 60 or len(pts) < 2 or not (np.diff(pts) > 0).all():
        raise ValueError("Check timestamps and frame rate (1–60 fps)")
    t = np.arange(max(1, round(duration * fps))) / fps
    idx = np.searchsorted((pts[1:] + pts[:-1]) / 2, t)
    return t, idx


def repair(x, valid, fps):
    x = x.copy()
    good = np.flatnonzero(valid)
    if len(good) < 3 or len(good) < len(x) * .75:
        raise ValueError("Too few poses. Use one full-body dancer in good light.")
    longest = np.diff(np.r_[-1, good, len(x)]).max() - 1
    if longest > max(2, round(.4 * fps)):
        raise ValueError("Lost dancer for over 0.4 seconds. Trim the shot or crop.")
    flat = x.reshape(len(x), -1)
    for col in flat.T:
        col[~valid] = np.interp(np.flatnonzero(~valid), good, col[good])
    return x


def smooth(x, fps, seconds):
    if not 0 <= seconds <= .2:
        raise ValueError("Smoothing must be between 0 and 0.2 seconds")
    if seconds == 0:
        return x.copy()
    # Only replace spikes, then filter symmetrically to avoid a temporal delay.
    mid = median_filter(x, size=(3,) + (1,) * (x.ndim-1), mode='nearest')
    clean = np.where(np.abs(x-mid) > .055, mid, x)
    return gaussian_filter1d(clean, max(.25, seconds * fps), axis=0, mode="nearest")


def foot_contacts(screen, fps):
    """Ground proximity plus low image velocity, left then right, in metres."""
    feet = np.maximum(screen[:, [29, 30], 1], screen[:, [31, 32], 1])
    centers = (screen[:, [29, 30], :] + screen[:, [31, 32], :]) / 2
    speed = np.linalg.norm(np.gradient(centers, axis=0), axis=-1) * fps
    floor = np.percentile(feet, 93, axis=0)
    planted = (speed < .44) & (feet > floor - .078)
    return median_filter(planted.astype('uint8'), (3, 1), mode='nearest').astype(bool)


def solve(x, fps, seconds):
    screen, world = x[:, :, :2], x[:, :, 2:5]
    hip = screen[:, [23,24]].mean(1)
    chest = screen[:, [11,12]].mean(1)
    span = np.median(np.linalg.norm(chest - hip, axis=-1))
    if span < 10:
        raise ValueError("Subject too small to estimate scale")
    screen = smooth(screen * (.51/span), fps, seconds)
    # Metric landmarks are hip-relative. Recover travel in the image plane,
    # retaining the detector's depth (forward travel is ambiguous in one view).
    center = screen[:, [23,24]].mean(1)
    root = np.zeros((len(x), 3))
    root[:, 0] = center[:,0] - center[0,0]
    root[:, 2] = np.percentile(screen[:,[29,30,31,32],1], 97) - center[:,1]
    points = world[:, :, [0,2,1]] * [1,1,-1]
    points -= points[:,[23,24]].mean(1)[:,None]
    points = smooth(points, fps, seconds)
    # Keep part of the observed 2D silhouette to reduce depth hallucination.
    for j, sign in ((0,1),(2,-1)):
        points[:,:,j] = .66 * points[:,:,j] + .34 * sign * (
            screen[:,:,j//2] - center[:,None,j//2])
    return points + root[:,None], foot_contacts(screen, fps)


def capture(video, out, *, fps=30, seconds=.038, crop=None, progress=print):
    import mediapipe as mp
    video = Path(video).resolve(strict=True)
    metadata, pts = probe_video(video)
    t, indices = clock(pts, metadata['duration_s'], fps)
    if len(t) < 4:
        raise ValueError("Video too short")
    if crop is not None:
        x, y, w, h = crop
        if min(x,y) < 0 or min(w,h) <= 0 or x+w>1 or y+h>1:
            raise ValueError("Use a normalized crop x y width height")
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError("OpenCV cannot decode this MP4")
    raw = np.full((len(t), 33, 6), np.nan, np.float32)
    pos = -1
    try:
        with mp.solutions.pose.Pose(model_complexity=1, smooth_landmarks=False,
                min_detection_confidence=.45, min_tracking_confidence=.5) as pose:
            for i, index in enumerate(indices):
                if i and index == pos:
                    raw[i] = raw[i-1]
                    continue
                while pos < index:
                    ok, frame = cap.read()
                    if not ok:
                        raise ValueError(f"Decoder stopped at frame {pos}")
                    pos += 1
                H, W = frame.shape[:2]
                if crop is not None:
                    frame = frame[int(y*H):int((y+h)*H), int(x*W):int((x+w)*W)]
                    H,W = frame.shape[:2]
                if min(W,H)<32:
                    raise ValueError("Crop too small")
                if max(W,H) > 1080:
                    r = 1080 / max(W,H)
                    frame = cv2.resize(frame, None, fx=r, fy=r, interpolation=cv2.INTER_AREA)
                result = pose.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                if result.pose_landmarks and result.pose_world_landmarks:
                    raw[i] = [[p.x*W, p.y*H, q.x, q.y, q.z, p.visibility]
                              for p,q in zip(result.pose_landmarks.landmark,
                                             result.pose_world_landmarks.landmark)]
                if i % 30 == 0:
                    progress(f"Tracking {i+1} / {len(t)}")
    finally:
        cap.release()
    ok = np.isfinite(raw).all(axis=(1,2)) & (raw[:,[11,12,23,24],5].mean(axis=1)>.45)
    track = repair(raw, ok, fps)
    points, contacts = solve(track, fps, seconds)
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(out/'motion.npz', points=points.astype('f'), contacts=contacts,
                        fps=float(fps), source_frame=indices, time=t, detected=ok,
                        visibility=track[:,:,5], image_xy=track[:,:,:2])
    report = dict(frames=len(t), fps=fps, duration=metadata['duration_s'],
                  uneven_pts=metadata['uneven_pts'], detected=int(ok.sum()),
                  planted_frames=contacts.sum(axis=0).tolist(),
                  low_visibility_fraction=float((track[:,[15,16,27,28],5]<.45).mean()),
                  max_source_offset_ms=float(np.max(abs(t-np.asarray(pts)[indices]))*1000))
    (out/'capture.json').write_text(json.dumps(report,indent=2)+'\n')
    progress(json.dumps(report))
    return report
