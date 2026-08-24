import argparse

import numpy as np
import torch
from PIL import Image, ImageDraw
from sam2.build_sam import build_sam2
from sam2.sam2_image_predictor import SAM2ImagePredictor


def main():
    parser = argparse.ArgumentParser(description='Segment one river image with SAM2 prompts.')
    parser.add_argument('image')
    parser.add_argument('--positive', nargs=2, action='append', type=float, required=True,
                        metavar=('X', 'Y'))
    parser.add_argument('--negative', nargs=2, action='append', type=float, default=[],
                        metavar=('X', 'Y'))
    parser.add_argument('--checkpoint', default='models/sam2.1_hiera_tiny.pt')
    parser.add_argument('--config', default='configs/sam2.1/sam2.1_hiera_t.yaml')
    parser.add_argument('--mask', default='data/sam2_mask.png')
    parser.add_argument('--overlay', default='images/sam2_overlay.png')
    args = parser.parse_args()

    image = Image.open(args.image).convert('RGB')
    points = np.asarray(args.positive + args.negative, dtype=np.float32)
    labels = np.asarray([1] * len(args.positive) + [0] * len(args.negative))

    model = build_sam2(args.config, args.checkpoint, device='cuda')
    predictor = SAM2ImagePredictor(model)
    with torch.inference_mode(), torch.autocast('cuda', dtype=torch.bfloat16):
        predictor.set_image(np.asarray(image).copy())
        masks, scores, _ = predictor.predict(
            point_coords=points,
            point_labels=labels,
            multimask_output=True,
        )
    mask = masks[scores.argmax()] > 0
    Image.fromarray(mask.astype(np.uint8) * 255).save(args.mask)

    overlay = np.asarray(image).copy()
    overlay[mask] = overlay[mask] * 0.45 + np.array([0, 180, 255]) * 0.55
    overlay = Image.fromarray(overlay.astype(np.uint8))
    draw = ImageDraw.Draw(overlay)
    for (x, y), label in zip(points, labels):
        color = 'lime' if label else 'red'
        draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=color, outline='white', width=2)
    overlay.save(args.overlay)
    print(f'score={scores.max():.3f}, area={mask.sum():,} pixels')


if __name__ == '__main__':
    main()
