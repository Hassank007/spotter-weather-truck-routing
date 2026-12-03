import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { memo, useEffect, useMemo, useRef } from 'react'
import {
  CircleMarker,
  ImageOverlay,
  MapContainer,
  Marker,
  Pane,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet'
import { formatDuration, formatMiles, formatTime } from '../format'
import { LEVEL_STYLE } from '../risk'
import type { Checkpoint, RouteOption, TripPlan } from '../types'

export interface FocusRequest {
  routeId: string
  index: number
  nonce: number
}

interface Props {
  plan: TripPlan | null
  selectedId: string | null
  onSelectRoute: (id: string) => void
  heatmapUrl: string | null
  heatmapOpacity: number
  hour: number
  focus: FocusRequest | null
}

const US_CENTER: [number, number] = [39.5, -98.35]

const truckIcon = L.divIcon({
  className: 'truck-icon',
  html: `<svg viewBox="0 0 24 24" width="30" height="30" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#111827" stroke="#fff" stroke-width="2"/><path fill="#fff" d="M5 8h8v6H5zM13 10h3l2 2v2h-5zM7.5 16.5a1.2 1.2 0 1 0 0-.01zM15.5 16.5a1.2 1.2 0 1 0 0-.01z"/></svg>`,
  iconSize: [30, 30],
  iconAnchor: [15, 15],
})

function FitToPlan({ plan }: { plan: TripPlan | null }) {
  const map = useMap()
  useEffect(() => {
    if (!plan) return
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => r.path))
    // Extra bottom padding keeps the routes clear of the heatmap controls.
    map.fitBounds(bounds, { paddingTopLeft: [40, 40], paddingBottomRight: [40, 150] })
  }, [map, plan])
  return null
}

function FocusController({
  focus,
  markers,
}: {
  focus: FocusRequest | null
  markers: React.RefObject<Map<string, L.CircleMarker>>
}) {
  const map = useMap()
  useEffect(() => {
    if (!focus) return
    const m = markers.current.get(`${focus.routeId}-${focus.index}`)
    if (!m) return
    map.flyTo(m.getLatLng(), Math.max(map.getZoom(), 8), { duration: 0.6 })
    map.once('moveend', () => m.openPopup())
  }, [map, focus, markers])
  return null
}

function CheckpointPopup({ cp, route, timeZone }: { cp: Checkpoint; route: RouteOption; timeZone: string }) {
  const s = LEVEL_STYLE[cp.level]
  const title =
    cp.kind === 'origin' ? 'Departure' : cp.kind === 'destination' ? 'Destination' : `Checkpoint at mile ${cp.mile}`
  return (
    <div className="cp-popup">
      <div className="cp-popup__title">
        {route.name} · {title}
      </div>
      <div className="cp-popup__eta">ETA {formatTime(cp.eta, timeZone)}</div>
      <span className="cp-popup__level" style={{ background: s.color, color: s.text }}>
        {s.label}
      </span>
      {cp.weather ? (
        <dl>
          <dt>Wind</dt>
          <dd>
            {cp.weather.wind_mph.toFixed(0)} mph (gusts {cp.weather.gust_mph.toFixed(0)})
          </dd>
          <dt>Rain</dt>
          <dd>{cp.weather.rain_in_hr.toFixed(2)} in/hr</dd>
          <dt>Snow</dt>
          <dd>{cp.weather.snow_in_hr.toFixed(2)} in/hr</dd>
        </dl>
      ) : null}
      {cp.reasons.length > 0 ? (
        <ul>
          {cp.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      ) : (
        <p>All hazards below Moderate thresholds.</p>
      )}
      <p className="cp-popup__muted">Covers {cp.represents_mi} mi of the route</p>
    </div>
  )
}

const RouteLayer = memo(function RouteLayer({
  route,
  selected,
  timeZone,
  onSelect,
  markers,
}: {
  route: RouteOption
  selected: boolean
  timeZone: string
  onSelect: (id: string) => void
  markers: React.RefObject<Map<string, L.CircleMarker>>
}) {
  const summary = (
    <div>
      <strong>
        {route.name}
        {route.recommended ? ' (recommended)' : ''}
      </strong>
      <br />
      {formatDuration(route.duration_s)} · {formatMiles(route.distance_mi)}
      <br />
      Severe {formatMiles(route.stats.miles_by_level.severe)} · High {formatMiles(route.stats.miles_by_level.high)}
      {route.stats.miles_by_level.no_travel > 0 && (
        <>
          <br />
          No Travel {formatMiles(route.stats.miles_by_level.no_travel)}
        </>
      )}
      {!selected && (
        <>
          <br />
          <em>Click to select</em>
        </>
      )}
    </div>
  )
  return (
    <>
      {selected ? (
        <>
          <Polyline positions={route.path} pathOptions={{ color: '#111827', weight: 9, opacity: 0.55 }} />
          {route.segments.map((seg, i) => (
            <Polyline
              key={i}
              positions={seg.path}
              pathOptions={{ color: LEVEL_STYLE[seg.level].color, weight: 5, opacity: 1 }}
            >
              <Tooltip sticky>{summary}</Tooltip>
            </Polyline>
          ))}
        </>
      ) : (
        <Polyline
          positions={route.path}
          pathOptions={{ color: '#475569', weight: 5, opacity: 0.55, dashArray: '8 8' }}
          eventHandlers={{ click: () => onSelect(route.id) }}
        >
          <Tooltip sticky>{summary}</Tooltip>
        </Polyline>
      )}
      {route.checkpoints.map((cp) => {
        const end = cp.kind !== 'checkpoint'
        return (
          <CircleMarker
            key={cp.index}
            ref={(m) => {
              const k = `${route.id}-${cp.index}`
              if (m) markers.current.set(k, m)
              else markers.current.delete(k)
            }}
            center={[cp.lat, cp.lon]}
            radius={selected ? (end ? 8 : 6) : 4}
            pathOptions={{
              color: '#ffffff',
              weight: selected ? 2 : 1,
              fillColor: LEVEL_STYLE[cp.level].color,
              fillOpacity: selected ? 1 : 0.75,
            }}
          >
            <Popup>
              <CheckpointPopup cp={cp} route={route} timeZone={timeZone} />
            </Popup>
          </CircleMarker>
        )
      })}
    </>
  )
})

function TripMap({ plan, selectedId, onSelectRoute, heatmapUrl, heatmapOpacity, hour, focus }: Props) {
  const markers = useRef(new Map<string, L.CircleMarker>())
  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null
  // Draw unselected routes first so the selected one sits on top.
  const ordered = useMemo(
    () => (plan ? [...plan.routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId)) : []),
    [plan, selectedId],
  )
  const truck = selected?.positions[hour]

  return (
    <MapContainer
      center={US_CENTER}
      zoom={4}
      preferCanvas
      style={{ height: '100%', width: '100%' }}
      aria-label="Route map. Checkpoint details are also listed in the checkpoint table."
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      <Pane name="heatmap" style={{ zIndex: 350 }}>
        {plan?.heatmap && heatmapUrl && (
          <ImageOverlay
            url={heatmapUrl}
            bounds={plan.heatmap.bounds}
            opacity={heatmapOpacity}
            className="heatmap-overlay"
          />
        )}
      </Pane>
      {plan &&
        ordered.map((r) => (
          <RouteLayer
            key={r.id}
            route={r}
            selected={r.id === selectedId}
            timeZone={plan.timezone}
            onSelect={onSelectRoute}
            markers={markers}
          />
        ))}
      {plan && truck && (
        <Marker position={truck.at} icon={truckIcon} keyboard={false} zIndexOffset={1000}>
          <Tooltip direction="top" offset={[0, -14]}>
            {selected?.name}:{' '}
            {truck.state === 'driving' ? 'driving' : truck.state === 'arrived' ? 'arrived' : 'not departed yet'} at +
            {hour} h
          </Tooltip>
        </Marker>
      )}
      <FitToPlan plan={plan} />
      <FocusController focus={focus} markers={markers} />
    </MapContainer>
  )
}

export default memo(TripMap)
