import StarIcon from '@mui/icons-material/Star'
import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import Chip from '@mui/material/Chip'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { memo } from 'react'
import { formatDuration, formatMiles, formatTime } from '../format'
import { LEVELS, LEVEL_STYLE } from '../risk'
import type { RouteOption } from '../types'
import LevelChip from './LevelChip'

interface Props {
  route: RouteOption
  timeZone: string
  selected: boolean
  onSelect: (id: string) => void
}

function RiskBar({ route }: { route: RouteOption }) {
  const total = route.distance_mi || 1
  const parts = LEVELS.map((lv) => ({ lv, mi: route.stats.miles_by_level[lv] })).filter((p) => p.mi > 0)
  if (route.stats.unknown_miles > 0) parts.push({ lv: 'unknown' as never, mi: route.stats.unknown_miles })
  const label = parts.map((p) => `${LEVEL_STYLE[p.lv].label} ${Math.round(p.mi)} miles`).join(', ')
  return (
    <Box
      role="img"
      aria-label={`Miles by risk level: ${label}`}
      sx={{ display: 'flex', height: 8, borderRadius: 4, overflow: 'hidden', bgcolor: 'grey.200' }}
    >
      {parts.map((p) => (
        <Box key={p.lv} sx={{ width: `${(p.mi / total) * 100}%`, bgcolor: LEVEL_STYLE[p.lv].color }} />
      ))}
    </Box>
  )
}

function Metric({ label, value, emphasis }: { label: string; value: string; emphasis?: boolean }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="caption" color="text.secondary" component="div" noWrap>
        {label}
      </Typography>
      <Typography
        variant="body2"
        component="div"
        sx={{ fontWeight: emphasis ? 700 : 500, fontVariantNumeric: 'tabular-nums' }}
      >
        {value}
      </Typography>
    </Box>
  )
}

function RouteCard({ route, timeZone, selected, onSelect }: Props) {
  const s = route.stats
  const flagged = s.miles_by_level.no_travel > 0
  return (
    <Box
      component="li"
      sx={{
        position: 'relative',
        listStyle: 'none',
        borderRadius: 2,
        border: '1px solid',
        borderColor: selected ? 'primary.main' : 'divider',
        boxShadow: selected ? (t) => `0 0 0 1px ${t.palette.primary.main}` : 'none',
        bgcolor: selected ? 'rgba(29, 78, 216, 0.03)' : 'background.paper',
        p: 1.75,
        transition: 'border-color 120ms, box-shadow 120ms',
        '&:hover': { borderColor: selected ? 'primary.main' : 'text.secondary' },
        '&:focus-within': { outline: '3px solid', outlineColor: 'primary.main', outlineOffset: 2 },
      }}
    >
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mb: 0.25 }}>
        <Typography component="h3" variant="subtitle1" sx={{ fontWeight: 700 }}>
          {/* Accessible card: the heading holds the button; ::after stretches its click area over the card. */}
          <ButtonBase
            onClick={() => onSelect(route.id)}
            aria-pressed={selected}
            disableRipple
            sx={{
              font: 'inherit',
              '&::after': { content: '""', position: 'absolute', inset: 0, borderRadius: 2, cursor: 'pointer' },
            }}
          >
            {route.name}
          </ButtonBase>
        </Typography>
        {route.recommended && (
          <Chip
            icon={<StarIcon />}
            label="Recommended"
            size="small"
            color="primary"
            sx={{ height: 22, fontWeight: 600 }}
          />
        )}
        <Box sx={{ flex: 1 }} />
        {s.worst_level && <LevelChip level={s.worst_level} prefix="Worst: " />}
      </Stack>
      <Typography variant="body2" color="text.secondary" noWrap title={route.via} sx={{ mb: 1.25 }}>
        via {route.via || 'unnamed roads'}
      </Typography>

      <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 1, mb: 1.25 }}>
        <Metric label="Drive time" value={formatDuration(route.duration_s)} emphasis />
        <Metric label="Distance" value={formatMiles(route.distance_mi)} />
        <Metric label="Arrives" value={formatTime(route.arrival, timeZone)} />
        <Metric label="Severe miles" value={formatMiles(s.miles_by_level.severe)} emphasis={s.miles_by_level.severe > 0} />
        <Metric label="High miles" value={formatMiles(s.miles_by_level.high)} />
        <Metric label="Avg risk (0–4)" value={s.average_risk === null ? '–' : s.average_risk.toFixed(2)} />
      </Box>

      <RiskBar route={route} />

      {flagged && (
        <Typography variant="body2" sx={{ mt: 1, color: LEVEL_STYLE.no_travel.color, fontWeight: 700 }}>
          ⚠ {formatMiles(s.miles_by_level.no_travel)} in No Travel conditions
        </Typography>
      )}
      <Typography variant="caption" component="p" sx={{ mt: 1.25, fontWeight: 700, color: 'text.secondary' }}>
        {route.recommended ? 'Why this route' : 'Why not this route'}
      </Typography>
      <Box component="ul" sx={{ m: 0, mt: 0.25, pl: 2.25, color: 'text.secondary' }}>
        {route.reasons.map((r) => (
          <Typography key={r} component="li" variant="body2">
            {r}
          </Typography>
        ))}
      </Box>
      {route.notes.map((n) => (
        <Typography key={n} variant="caption" color="text.secondary" component="p" sx={{ mt: 0.75 }}>
          {n}
        </Typography>
      ))}
    </Box>
  )
}

export default memo(RouteCard)
