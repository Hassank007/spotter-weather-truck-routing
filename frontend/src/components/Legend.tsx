import Box from '@mui/material/Box'
import Paper from '@mui/material/Paper'
import Typography from '@mui/material/Typography'
import { LEVELS, LEVEL_STYLE } from '../risk'

export default function Legend() {
  return (
    <Paper elevation={2} sx={{ px: 1.25, py: 1, borderRadius: 2 }} component="section" aria-labelledby="legend-title">
      <Typography id="legend-title" variant="caption" component="h2" sx={{ fontWeight: 700, display: 'block', mb: 0.5 }}>
        Risk level
      </Typography>
      <Box component="ul" sx={{ m: 0, p: 0, listStyle: 'none', display: 'grid', gap: 0.4 }}>
        {LEVELS.map((lv) => (
          <Box component="li" key={lv} sx={{ display: 'flex', alignItems: 'center', gap: 0.75, fontSize: 12 }}>
            <Box
              aria-hidden
              sx={{ width: 12, height: 12, borderRadius: '50%', bgcolor: LEVEL_STYLE[lv].color, border: '1px solid #fff' }}
            />
            {LEVEL_STYLE[lv].label}
          </Box>
        ))}
        <Box component="li" sx={{ display: 'flex', alignItems: 'center', gap: 0.75, fontSize: 12 }}>
          <Box aria-hidden sx={{ width: 16, borderTop: '3px dashed #475569' }} />
          Other route (click)
        </Box>
      </Box>
    </Paper>
  )
}
