import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import FormControl from '@mui/material/FormControl'
import FormLabel from '@mui/material/FormLabel'
import InputAdornment from '@mui/material/InputAdornment'
import Link from '@mui/material/Link'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import { type FormEvent, useState } from 'react'
import { nextFullHour } from '../format'
import type { Place, TripRequest } from '../types'
import PlaceAutocomplete from './PlaceAutocomplete'

interface Props {
  loading: boolean
  onSubmit: (req: TripRequest) => void
}

const EXAMPLE = {
  origin: { label: 'Dallas, Texas', lat: 32.776272, lon: -96.796856 },
  destination: { label: 'Denver, Colorado', lat: 39.739236, lon: -104.984862 },
}

type Errors = Partial<Record<'origin' | 'destination' | 'departure' | 'load', string>>

export default function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>(null)
  const [destination, setDestination] = useState<Place | null>(null)
  const [departure, setDeparture] = useState(nextFullHour())
  const [load, setLoad] = useState('38000')
  const [interval, setIntervalMi] = useState<10 | 25 | 50>(25)
  const [errors, setErrors] = useState<Errors>({})
  // Remount the autocompletes when the example fills them, so their text updates.
  const [formKey, setFormKey] = useState(0)

  function validate(): Errors {
    const e: Errors = {}
    if (!origin) e.origin = 'Choose a starting place from the list'
    if (!destination) e.destination = 'Choose a destination from the list'
    if (origin && destination && origin.label === destination.label)
      e.destination = 'Destination must differ from origin'
    if (!departure) e.departure = 'Enter a departure date and time'
    const n = Number(load)
    if (load.trim() === '' || !Number.isFinite(n) || n < 0 || n > 80000)
      e.load = 'Enter a load between 0 and 80,000 lb'
    return e
  }

  function handleSubmit(ev: FormEvent) {
    ev.preventDefault()
    const e = validate()
    setErrors(e)
    if (Object.keys(e).length > 0 || !origin || !destination) {
      // Move focus to the first invalid field (WCAG 3.3.1 error identification).
      const first = (['origin', 'destination', 'departure', 'load'] as const).find((k) => e[k])
      if (first) document.getElementById(`trip-${first}`)?.focus()
      return
    }
    onSubmit({ origin, destination, departure, load_lb: Number(load), interval_mi: interval })
  }

  function fillExample() {
    setOrigin(EXAMPLE.origin)
    setDestination(EXAMPLE.destination)
    setErrors({})
    setFormKey((k) => k + 1)
  }

  return (
    <Box component="form" onSubmit={handleSubmit} noValidate aria-labelledby="trip-form-title">
      <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'baseline', mb: 1.5 }}>
        <Typography id="trip-form-title" component="h2" variant="subtitle1" sx={{ fontWeight: 700 }}>
          Plan a trip
        </Typography>
        <Link component="button" type="button" variant="body2" onClick={fillExample}>
          Use example: Dallas → Denver
        </Link>
      </Stack>
      <Stack spacing={2} key={formKey}>
        <PlaceAutocomplete
          id="trip-origin"
          label="Origin"
          value={origin}
          onChange={setOrigin}
          error={errors.origin}
        />
        <PlaceAutocomplete
          id="trip-destination"
          label="Destination"
          value={destination}
          onChange={setDestination}
          error={errors.destination}
        />
        <Stack direction="row" spacing={1.5}>
          <TextField
            id="trip-departure"
            label="Departure"
            type="datetime-local"
            required
            value={departure}
            onChange={(e) => setDeparture(e.target.value)}
            error={Boolean(errors.departure)}
            helperText={errors.departure ?? "Local time at the origin"}
            slotProps={{ inputLabel: { shrink: true }, htmlInput: { step: 3600 } }}
            sx={{ flex: 1.4 }}
          />
          <TextField
            id="trip-load"
            label="Load weight"
            required
            value={load}
            onChange={(e) => setLoad(e.target.value.replace(/[^\d.]/g, ''))}
            error={Boolean(errors.load)}
            helperText={errors.load ?? '0 – 80,000'}
            slotProps={{
              htmlInput: { inputMode: 'numeric' },
              input: { endAdornment: <InputAdornment position="end">lb</InputAdornment> },
            }}
            sx={{ flex: 1 }}
          />
        </Stack>
        <FormControl>
          <FormLabel id="interval-label" sx={{ mb: 0.75, fontSize: 14 }}>
            Weather checkpoint every
          </FormLabel>
          <ToggleButtonGroup
            exclusive
            fullWidth
            size="small"
            color="primary"
            value={interval}
            onChange={(_, v: 10 | 25 | 50 | null) => v && setIntervalMi(v)}
            aria-labelledby="interval-label"
          >
            {[10, 25, 50].map((v) => (
              <ToggleButton key={v} value={v}>
                {v} miles
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </FormControl>
        <Button type="submit" variant="contained" size="large" disabled={loading} aria-busy={loading}>
          {loading ? 'Checking routes and weather…' : 'Find safest route'}
        </Button>
      </Stack>
    </Box>
  )
}
