import random
import math
import numpy as np
from PIL import Image, ImageDraw
import imageio

# --- CONFIGURATION ---
IMAGE_PATH = "Maelle.png"
OUTPUT_PATH = "Maelle_petals.mp4"
FPS = 30
DURATION_SEC = 60  # Animation duration in seconds
TOTAL_FRAMES = FPS * DURATION_SEC
NUM_PETALS = 33    # Number of active petals on screen

# Load the background image
bg = Image.open(IMAGE_PATH).convert("RGBA")
WIDTH, HEIGHT = bg.size

# --- FAST MOTION BLUR ---
def apply_motion_blur_fast(pil_img, length=10, angle_deg=0):
    if length <= 1:
        return pil_img

    # Rotate once to align motion direction horizontally
    rotated = pil_img.rotate(-angle_deg, resample=Image.Resampling.BILINEAR, expand=True)
    arr = np.asarray(rotated, dtype=np.float32)

    # Fast cumulative-sum horizontal blur (O(1) regardless of length)
    k = int(length)
    pad_left = k // 2
    pad_right = k - pad_left - 1
    padded = np.pad(arr, ((0, 0), (pad_left, pad_right), (0, 0)), mode='constant')

    csum = np.cumsum(padded, axis=1)
    csum = np.pad(csum, ((0, 0), (1, 0), (0, 0)), mode='constant')
    blurred = (csum[:, k:, :] - csum[:, :-k, :]) / k

    result = Image.fromarray(np.clip(blurred, 0, 255).astype(np.uint8), mode="RGBA")
    return result.rotate(angle_deg, resample=Image.Resampling.BILINEAR, expand=True)

# --- PETAL GENERATOR ---
def create_petal_sprite(base_size):
    pad = int(base_size * 0.5) + 12
    w = int(base_size * 2.2) + pad * 2
    h = int(base_size * 2.2) + pad * 2

    # Draw at 2x resolution for smooth edges, then downscale
    scale = 2
    img = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx, cy = (w * scale) // 2, (h * scale) // 2

    length = base_size * random.uniform(0.85, 1.35) * scale
    width = base_size * random.uniform(0.35, 0.72) * scale
    bend = random.uniform(-0.28, 0.28) * width
    tip_power = random.uniform(0.65, 1.25)
    wobble_freq = random.choice([2, 3])
    wobble_amp = random.uniform(0.0, 0.08)

    num_points = 48
    points = []

    for i in range(num_points):
        t = (i / num_points) * 2 * math.pi
        nx = math.cos(t)
        taper = (0.5 + 0.5 * nx) ** tip_power
        ny = math.sin(t) * (0.4 + 0.9 * taper)
        ny *= (1.0 + wobble_amp * math.sin(t * wobble_freq))

        px = cx + nx * (length * 0.65)
        py = cy + ny * (width * 0.65) + bend * (nx ** 2)
        points.append((px, py))

    # Fully opaque (alpha=255)
    tint = random.randint(238, 255)
    draw.polygon(points, fill=(tint, tint, min(255, tint + 3), 255))

    return img.resize((w, h), resample=Image.Resampling.LANCZOS)

class Petal:
    def __init__(self):
        self.reset(random_x=True)

    def reset(self, random_x=False):
        self.depth = random.uniform(0.2, 1.0)

        if random_x:
            self.x = random.uniform(-100, WIDTH)
            self.y = random.uniform(-100, HEIGHT)
        else:
            if random.random() < 0.6:
                self.x = random.uniform(-150, -30)
                self.y = random.uniform(-100, HEIGHT * 0.8)
            else:
                self.x = random.uniform(-50, WIDTH * 0.5)
                self.y = random.uniform(-150, -30)

        size = int(random.uniform(35, 60) * (self.depth * 1.4))

        self.vx = random.uniform(3.0, 6.5) * (0.6 + self.depth)
        self.vy = random.uniform(1.0, 2.2) * (0.6 + self.depth)

        self.angle = random.uniform(0, 360)
        self.spin_speed = random.uniform(-2.0, 2.0)
        self.sway_phase = random.uniform(0, math.pi * 2)
        self.sway_speed = random.uniform(0.03, 0.07)
        self.sway_amp = random.uniform(0.4, 1.2)

        # Generate petal AND pre-apply motion blur ONCE per petal (massive speedup!)
        base_sprite = create_petal_sprite(size)
        move_angle = math.degrees(math.atan2(self.vy, self.vx))
        blur_len = int(max(1, (self.vx + self.vy) * (1.2 + self.depth * 1.8)))
        self.blurred_sprite = apply_motion_blur_fast(base_sprite, length=blur_len, angle_deg=move_angle)

    def update(self):
        self.sway_phase += self.sway_speed
        self.x += self.vx + math.sin(self.sway_phase) * self.sway_amp
        self.y += self.vy + math.cos(self.sway_phase * 0.8) * (self.sway_amp * 0.5)
        self.angle += self.spin_speed

        if self.x > WIDTH + 120 or self.y > HEIGHT + 120:
            self.reset(random_x=False)

    def draw(self, canvas):
        half_w = WIDTH / 2.0
        if self.x <= half_w:
            fade = 1.0
        elif self.x >= WIDTH:
            fade = 0.0
        else:
            fade = 1.0 - ((self.x - half_w) / half_w)

        if fade <= 0.0:
            return

        # Rotate pre-blurred sprite (using BILINEAR for speed)
        sprite = self.blurred_sprite.rotate(self.angle, resample=Image.Resampling.BILINEAR, expand=True)

        # Fast fade-out using numpy instead of pixel-by-pixel lambda
        if fade < 1.0:
            arr = np.array(sprite, copy=True)
            arr[:, :, 3] = (arr[:, :, 3] * fade).astype(np.uint8)
            sprite = Image.fromarray(arr, mode="RGBA")

        px = int(self.x - sprite.width / 2)
        py = int(self.y - sprite.height / 2)
        canvas.alpha_composite(sprite, (px, py))

petals = [Petal() for _ in range(NUM_PETALS)]
petals.sort(key=lambda p: p.depth)

# --- VIDEO RENDERING ---
print(f"Generating {TOTAL_FRAMES} frames...")
writer = imageio.get_writer(
    OUTPUT_PATH,
    fps=FPS,
    codec='libx264',
    pixelformat='yuv420p',
    output_params=[
        '-crf', '22',
        '-maxrate', '6M',
        '-bufsize', '12M',
        '-preset', 'medium',
        '-profile:v', 'high',
        '-level', '4.1',
        '-g', '30',
        '-movflags', '+faststart'
    ]
)

for i in range(TOTAL_FRAMES):
    frame = bg.copy()

    for petal in petals:
        petal.update()
        petal.draw(frame)

    rgb_frame = np.asarray(frame.convert("RGB"))
    writer.append_data(rgb_frame)

    if (i + 1) % FPS == 0:
        print(f"Progress: {(i + 1) // FPS}/{DURATION_SEC} seconds")

writer.close()
print(f"Done! The animation has been saved as {OUTPUT_PATH}")
