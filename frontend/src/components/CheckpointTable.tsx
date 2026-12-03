import Box from '@mui/material/Box'
import Link from '@mui/material/Link'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import { memo } from 'react'
import { formatTime } from '../format'
import type { RouteOption } from '../types'
import LevelChip from './LevelChip'

interface Props {
  route: RouteOption
  timeZone: string
  onShow: (index: number) => void
}

/** Text alternative to the map: every checkpoint of the selected route (WCAG 1.1.1 / 1.3.1). */
function CheckpointTable({ route, timeZone, onShow }: Props) {
  return (
    <TableContainer sx={{ maxHeight: 380, border: 1, borderColor: 'divider', borderRadius: 1 }}>
      <Table size="small" stickyHeader aria-label={`Weather checkpoints for ${route.name}`}>
        <caption style={{ captionSide: 'bottom', textAlign: 'left', padding: '8px 12px', fontSize: 12 }}>
          Wind and gusts in mph; rain and snow in inches per hour. ETAs in {timeZone}.
        </caption>
        <TableHead>
          <TableRow sx={{ '& th': { whiteSpace: 'nowrap', fontWeight: 700 } }}>
            <TableCell scope="col">Mile</TableCell>
            <TableCell scope="col">ETA</TableCell>
            <TableCell scope="col">Wind</TableCell>
            <TableCell scope="col">Gust</TableCell>
            <TableCell scope="col">Rain</TableCell>
            <TableCell scope="col">Snow</TableCell>
            <TableCell scope="col">Risk</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {route.checkpoints.map((cp) => (
            <TableRow key={cp.index} hover>
              <TableCell component="th" scope="row">
                <Link
                  component="button"
                  type="button"
                  onClick={() => onShow(cp.index)}
                  aria-label={`Mile ${cp.mile}: show on map`}
                  sx={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  {cp.kind === 'origin' ? 'Start' : cp.kind === 'destination' ? `End ${Math.round(cp.mile)}` : cp.mile}
                </Link>
              </TableCell>
              <TableCell sx={{ whiteSpace: 'nowrap' }}>{formatTime(cp.eta, timeZone)}</TableCell>
              <TableCell sx={{ fontVariantNumeric: 'tabular-nums' }}>
                {cp.weather ? cp.weather.wind_mph.toFixed(0) : '–'}
              </TableCell>
              <TableCell sx={{ fontVariantNumeric: 'tabular-nums' }}>
                {cp.weather ? cp.weather.gust_mph.toFixed(0) : '–'}
              </TableCell>
              <TableCell sx={{ fontVariantNumeric: 'tabular-nums' }}>
                {cp.weather ? cp.weather.rain_in_hr.toFixed(2) : '–'}
              </TableCell>
              <TableCell sx={{ fontVariantNumeric: 'tabular-nums' }}>
                {cp.weather ? cp.weather.snow_in_hr.toFixed(2) : '–'}
              </TableCell>
              <TableCell>
                <LevelChip level={cp.level} />
                {cp.reasons.length > 0 && (
                  <Box component="span" sx={{ display: 'block', fontSize: 12, color: 'text.secondary', mt: 0.25 }}>
                    {cp.reasons.join('; ')}
                  </Box>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  )
}

export default memo(CheckpointTable)
