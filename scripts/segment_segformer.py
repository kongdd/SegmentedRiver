import argparse

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor


def starts(length, tile, stride):
    values = list(range(0, length - tile + 1, stride))
    if values[-1] != length - tile:
        values.append(length - tile)
    return values


def load_segmenter(name, local_files_only=False):
    processor = SegformerImageProcessor.from_pretrained(
        name, local_files_only=local_files_only)
    model = SegformerForSemanticSegmentation.from_pretrained(
        name, local_files_only=local_files_only).cuda().eval()
    labels = [x for x in ('water', 'whitewater', 'sea', 'river', 'lake')
              if x in model.config.label2id]
    if not labels:
        raise ValueError('model has no water-like class')
    return processor, model, [model.config.label2id[x] for x in labels], labels


def water_probability(image, processor, model, water_ids):
    device = next(model.parameters()).device
    inputs = processor(images=image, return_tensors='pt').to(device)
    with torch.inference_mode(), torch.autocast(
            device.type, dtype=torch.bfloat16, enabled=device.type == 'cuda'):
        logits = model(**inputs).logits
        logits = F.interpolate(logits, size=(image.height, image.width),
                               mode='bilinear', align_corners=False)
        water = logits.softmax(1)[0, water_ids].sum(0)
    return water.float().cpu().numpy()


def main():
    parser = argparse.ArgumentParser(description='Segment water with a tiled SegFormer model.')
    parser.add_argument('image')
    parser.add_argument('--model', default='peldrak/segformer-b4-ade-finetuned-coastTrain')
    parser.add_argument('--tile', type=int, default=512)
    parser.add_argument('--stride', type=int, default=384)
    parser.add_argument('--threshold', type=float, default=0.5)
    parser.add_argument('--probability', default='data/segformer_water_probability.npy')
    parser.add_argument('--mask', default='data/segformer_water_mask.png')
    parser.add_argument('--overlay', default='images/segformer_water_overlay.png')
    args = parser.parse_args()

    image = Image.open(args.image).convert('RGB')
    width, height = image.size
    if min(width, height) < args.tile or not 0 < args.stride <= args.tile:
        parser.error('tile must fit the image and stride must be in [1, tile]')

    processor, model, water_ids, water_labels = load_segmenter(args.model)
    print(f'water labels: {water_labels}')
    probability = np.zeros((height, width), dtype=np.float32)
    weight = np.zeros_like(probability)
    windows = [(x, y) for y in starts(height, args.tile, args.stride)
               for x in starts(width, args.tile, args.stride)]

    for i, (x, y) in enumerate(windows, 1):
        tile = image.crop((x, y, x + args.tile, y + args.tile))
        water = water_probability(tile, processor, model, water_ids)
        probability[y:y + args.tile, x:x + args.tile] += water
        weight[y:y + args.tile, x:x + args.tile] += 1
        print(f'\rwindows: {i}/{len(windows)}', end='', flush=True)
    print()

    probability /= weight
    mask = probability >= args.threshold
    np.save(args.probability, probability)
    Image.fromarray(mask.astype(np.uint8) * 255).save(args.mask)
    overlay = np.asarray(image).copy()
    overlay[mask] = overlay[mask] * 0.45 + np.array([0, 180, 255]) * 0.55
    Image.fromarray(overlay.astype(np.uint8)).save(args.overlay)
    q = np.quantile(probability, (0.5, 0.9, 0.99, 1.0))
    print(f'water={mask.mean():.2%}; probability p50/p90/p99/max={q}')


if __name__ == '__main__':
    main()
