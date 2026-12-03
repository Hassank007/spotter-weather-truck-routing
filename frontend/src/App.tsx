import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Collapse from '@mui/material/Collapse'
import Divider from '@mui/material/Divider'
import LinearProgress from '@mui/material/LinearProgress'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { useCallback, useMemo, useRef, useState } from 'react'
import { planTrip } from './api'
import CheckpointTable from './components/CheckpointTable'
import HeatmapControls from './components/HeatmapControls'
import Legend from './components/Legend'
import RouteCard from './components/RouteCard'
import TripForm from './components/TripForm'
import TripMap, { type FocusRequest } from './components/TripMap'
import { formatTime } from './format'
import { frameToDataUrl } from './heatmap'
import type { HeatmapLayer, TripPlan, TripRequest } from './types'

export default function App() {
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [hour, setHour] = useState(0)
  const [layer, setLayer] = useState<HeatmapLayer>('risk')
  const [heatmapVisible, setHeatmapVisible] = useState(true)
  const [playing, setPlaying] = useState(false)
  const [showTable, setShowTable] = useState(false)
  const [focus, setFocus] = useState<FocusRequest | null>(null)
  const [announcement, setAnnouncement] = useState('')
  const inFlight = useRef<AbortController | null>(null)
  const resultsHeading = useRef<HTMLHeadingElement>(null)

  const handleSubmit = useCallback(async (req: TripRequest) => {
    inFlight.current?.abort()
    const controller = new AbortController()
    inFlight.current = controller
    setLoading(true)
    setError(null)
    setAnnouncement('Checking routes and weather…')
    try {
      const result = await planTrip(req, controller.signal)
      setPlan(result)
      setSelectedId(result.recommended_id)
      setHour(0)
      setPlaying(false)
      const rec = result.routes.find((r) => r.recommended)
      setAnnouncement(`${result.routes.length} routes found. Recommended: ${rec?.name}.`)
      requestAnimationFrame(() => resultsHeading.current?.focus())
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
      setError((e as Error).message)
      setAnnouncement('')
    } finally {
      if (inFlight.current === controller) setLoading(false)
    }
  }, [])

  // All 49 frames of the active layer are rendered once per result, so the
  // slider only swaps an image URL: no refetch, no recompute while dragging.
  const frames = useMemo(() => {
    if (!plan?.heatmap) return []
    const { rows, cols, layers } = plan.heatmap
    return layers[layer].map((frame) => frameToDataUrl(frame, rows, cols))
  }, [plan, layer])

  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null
  const ranked = useMemo(() => (plan ? [...plan.routes].sort((a, b) => a.rank - b.rank) : []), [plan])
  const showCheckpoint = useCallback(
    (index: number) => selectedId && setFocus({ routeId: selectedId, index, nonce: Date.now() }),
    [selectedId],
  )

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: { md: '100vh' }, minHeight: '100vh' }}>
      <a className="skip-link" href="#results">
        Skip to results
      </a>
      <Box
        component="header"
        sx={{
          px: 2.5,
          py: 1.25,
          borderBottom: 1,
          borderColor: 'divider',
          bgcolor: 'background.paper',
          display: 'flex',
          alignItems: 'baseline',
          gap: 1.5,
        }}
      >
        <Typography component="h1" variant="h6" sx={{ fontWeight: 800, letterSpacing: '-0.01em' }}>
          Truck Weather Router
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ display: { xs: 'none', sm: 'block' } }}>
          Weather-aware truck route planner
        </Typography>
      </Box>
      {loading && <LinearProgress aria-hidden sx={{ position: 'absolute', top: 0, left: 0, right: 0, zIndex: 2000 }} />}
      <div role="status" aria-live="polite" className="visually-hidden">
        {announcement}
      </div>

      <Box
        component="main"
        sx={{
          flex: 1,
          minHeight: 0,
          display: 'grid',
          gridTemplateColumns: { xs: '1fr', md: '420px 1fr', lg: '460px 1fr' },
          gridTemplateRows: { xs: 'auto 75vh', md: '1fr' },
        }}
      >
        <Box
          component="section"
          aria-label="Trip planner"
          sx={{
            overflowY: { md: 'auto' },
            borderRight: { md: 1 },
            borderColor: { md: 'divider' },
            bgcolor: 'background.default',
            p: 2.5,
          }}
        >
          <TripForm loading={loading} onSubmit={handleSubmit} />

          {error && (
            <Alert severity="error" sx={{ mt: 2 }} role="alert">
              {error}
            </Alert>
          )}

          <Box id="results" sx={{ mt: 3 }}>
            {!plan && !loading && !error && (
              <Typography variant="body2" color="text.secondary">
                Enter a trip to compare three routes. Each route is checked against the forecast at the time the
                truck reaches every checkpoint, then ranked by Severe miles, High miles, average risk and drive time.
              </Typography>
            )}
            {plan && (
              <>
                <Divider sx={{ mb: 2 }} />
                <Typography
                  ref={resultsHeading}
                  tabIndex={-1}
                  component="h2"
                  variant="subtitle1"
                  sx={{ fontWeight: 700, outline: 'none' }}
                >
                  {plan.origin.label} → {plan.destination.label}
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                  Departs {formatTime(plan.departure, plan.timezone)} · {plan.load_lb.toLocaleString()} lb · checkpoint
                  every {plan.interval_mi} mi
                </Typography>
                <Stack spacing={1} sx={{ mb: 1.5 }}>
                  {plan.warnings.map((w) => (
                    <Alert key={w} severity={w.includes('No Travel') ? 'warning' : 'info'} variant="outlined">
                      {w}
                    </Alert>
                  ))}
                </Stack>
                <Stack component="ul" spacing={1.5} sx={{ p: 0, m: 0 }} aria-label="Route options, best first">
                  {ranked.map((r) => (
                    <RouteCard
                      key={r.id}
                      route={r}
                      timeZone={plan.timezone}
                      selected={r.id === selectedId}
                      onSelect={setSelectedId}
                    />
                  ))}
                </Stack>
                {selected && (
                  <Box sx={{ mt: 2 }}>
                    <Button
                      variant="outlined"
                      size="small"
                      onClick={() => setShowTable((s) => !s)}
                      aria-expanded={showTable}
                      aria-controls="checkpoint-table"
                    >
                      {showTable ? 'Hide' : 'Show'} {selected.checkpoints.length} checkpoints for {selected.name}
                    </Button>
                    <Collapse in={showTable} id="checkpoint-table" sx={{ mt: 1.5 }} unmountOnExit>
                      <CheckpointTable route={selected} timeZone={plan.timezone} onShow={showCheckpoint} />
                    </Collapse>
                  </Box>
                )}
                <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 2 }}>
                  Drive times use the router's road speeds capped at {plan.truck_max_speed_mph} mph for a truck, with
                  no rest stops. Times are shown in the origin's time zone ({plan.timezone}).
                </Typography>
              </>
            )}
          </Box>
        </Box>

        <Box component="section" aria-label="Map" sx={{ position: 'relative', minHeight: 0 }}>
          <TripMap
            plan={plan}
            selectedId={selectedId}
            onSelectRoute={setSelectedId}
            heatmapUrl={heatmapVisible ? (frames[hour] ?? null) : null}
            heatmapOpacity={0.9}
            hour={hour}
            focus={focus}
          />
          <Box sx={{ position: 'absolute', top: 12, right: 12, zIndex: 1000 }}>
            <Legend />
          </Box>
          {plan?.heatmap && (
            <Box sx={{ position: 'absolute', left: 12, right: 12, bottom: 28, zIndex: 1000, maxWidth: 760, mx: 'auto' }}>
              <HeatmapControls
                hours={plan.heatmap.hours}
                hour={hour}
                onHour={setHour}
                startIso={plan.heatmap.start}
                timeZone={plan.timezone}
                layer={layer}
                onLayer={setLayer}
                visible={heatmapVisible}
                onVisible={setHeatmapVisible}
                playing={playing}
                onPlaying={setPlaying}
              />
            </Box>
          )}
        </Box>
      </Box>
    </Box>
  )
}
