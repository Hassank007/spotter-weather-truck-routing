import { LEVEL_STYLE, levelFromChar } from './risk'

/**
 * Decode one heatmap frame (one char per grid cell) into RGBA pixels.
 * Pure so it can be unit-tested without a canvas.
 */
export function frameToRgba(frame: string, rows: number, cols: number): Uint8ClampedArray {
  const px = new Uint8ClampedArray(rows * cols * 4)
  for (let i = 0; i < rows * cols; i++) {
    const level = levelFromChar(frame[i] ?? '.')
    if (!level) continue // transparent outside the corridor
    const s = LEVEL_STYLE[level]
    px[i * 4] = s.rgb[0]
    px[i * 4 + 1] = s.rgb[1]
    px[i * 4 + 2] = s.rgb[2]
    px[i * 4 + 3] = Math.round(s.heatAlpha * 255)
  }
  return px
}

/**
 * Render a frame to a tiny PNG (one pixel per cell). The map stretches it
 * over the corridor bounds and the browser's bilinear scaling blends
 * neighbouring cells, which gives the smooth heatmap look without any
 * per-frame work beyond swapping an image URL.
 */
export function frameToDataUrl(frame: string, rows: number, cols: number): string {
  const canvas = document.createElement('canvas')
  canvas.width = cols
  canvas.height = rows
  const ctx = canvas.getContext('2d')
  if (!ctx) return ''
  const image = ctx.createImageData(cols, rows)
  image.data.set(frameToRgba(frame, rows, cols))
  ctx.putImageData(image, 0, 0)
  return canvas.toDataURL('image/png')
}
