import PauseIcon from '@mui/icons-material/Pause'
import PlayArrowIcon from '@mui/icons-material/PlayArrow'
import Box from '@mui/material/Box'
import FormControlLabel from '@mui/material/FormControlLabel'
import IconButton from '@mui/material/IconButton'
import Paper from '@mui/material/Paper'
import Slider from '@mui/material/Slider'
import Stack from '@mui/material/Stack'
import Switch from '@mui/material/Switch'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { memo, useEffect } from 'react'
import { formatTime } from '../format'
import type { HeatmapLayer } from '../types'

interface Props {
  hours: number
  hour: number
  onHour: (h: number | ((prev: number) => number)) => void
  startIso: string
  timeZone: string
  layer: HeatmapLayer
  onLayer: (l: HeatmapLayer) => void
  visible: boolean
  onVisible: (v: boolean) => void
  playing: boolean
  onPlaying: (p: boolean) => void
}

const LAYERS: { value: HeatmapLayer; label: string }[] = [
  { value: 'risk', label: 'Overall risk' },
  { value: 'wind', label: 'Wind' },
  { value: 'rain', label: 'Rain' },
  { value: 'snow', label: 'Snow' },
]

const MARKS = [0, 6, 12, 18, 24, 30, 36, 42, 48].map((v) => ({ value: v, label: `${v}h` }))

function HeatmapControls(p: Props) {
  const { hours, hour, onHour, playing, onPlaying } = p
  const timeAt = (h: number) => formatTime(new Date(Date.parse(p.startIso) + h * 3600_000).toISOString(), p.timeZone)

  // Play advances one hour every 700 ms and stops at the end.
  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => onHour((h) => Math.min(h + 1, hours)), 700)
    return () => window.clearInterval(id)
  }, [playing, hours, onHour])
  useEffect(() => {
    if (playing && hour >= hours) onPlaying(false)
  }, [playing, hour, hours, onPlaying])

  return (
    <Paper elevation={3} sx={{ p: 1.5, pb: 0.5, borderRadius: 2 }} component="section" aria-labelledby="heatmap-title">
      <Stack direction="row" sx={{ alignItems: 'center', flexWrap: 'wrap', gap: 1, mb: 0.5 }}>
        <Typography id="heatmap-title" component="h2" variant="subtitle2" sx={{ fontWeight: 700 }}>
          Weather heatmap
        </Typography>
        <Typography variant="body2" sx={{ fontVariantNumeric: 'tabular-nums' }} aria-live="off">
          +{hour} h · {timeAt(hour)}
        </Typography>
        <Box sx={{ flex: 1 }} />
        <ToggleButtonGroup
          size="small"
          exclusive
          value={p.layer}
          onChange={(_, v: HeatmapLayer | null) => v && p.onLayer(v)}
          aria-label="Heatmap layer"
          disabled={!p.visible}
        >
          {LAYERS.map((l) => (
            <ToggleButton key={l.value} value={l.value} sx={{ py: 0.25, px: 1, fontSize: 12 }}>
              {l.label}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        <FormControlLabel
          control={<Switch size="small" checked={p.visible} onChange={(e) => p.onVisible(e.target.checked)} />}
          label="Show"
          sx={{ mr: 0, '& .MuiFormControlLabel-label': { fontSize: 14 } }}
        />
      </Stack>
      <Stack direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
        <IconButton
          onClick={() => {
            if (!playing && hour >= hours) onHour(0)
            onPlaying(!playing)
          }}
          aria-label={playing ? 'Pause forecast animation' : 'Play forecast animation'}
          size="small"
          color="primary"
        >
          {playing ? <PauseIcon /> : <PlayArrowIcon />}
        </IconButton>
        <Slider
          value={hour}
          min={0}
          max={hours}
          step={1}
          marks={MARKS}
          onChange={(_, v) => {
            onPlaying(false)
            onHour(v as number)
          }}
          valueLabelDisplay="auto"
          valueLabelFormat={(v) => `+${v} h`}
          getAriaValueText={(v) => `${v} hours after departure, ${timeAt(v)}`}
          aria-label="Forecast hour after departure"
          sx={{ mx: 1, '& .MuiSlider-markLabel': { fontSize: 11 } }}
        />
      </Stack>
    </Paper>
  )
}

export default memo(HeatmapControls)
