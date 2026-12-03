import Box from '@mui/material/Box'
import { LEVEL_STYLE } from '../risk'
import type { CheckpointLevel } from '../types'

/** Colour plus text label, so the level never depends on colour alone (WCAG 1.4.1). */
export default function LevelChip({ level, prefix = '' }: { level: CheckpointLevel; prefix?: string }) {
  const s = LEVEL_STYLE[level]
  return (
    <Box
      component="span"
      sx={{
        display: 'inline-block',
        px: 1,
        py: 0.25,
        borderRadius: 1,
        fontSize: 12,
        fontWeight: 700,
        lineHeight: 1.4,
        whiteSpace: 'nowrap',
        bgcolor: s.color,
        color: s.text,
      }}
    >
      {prefix}
      {s.label}
    </Box>
  )
}
