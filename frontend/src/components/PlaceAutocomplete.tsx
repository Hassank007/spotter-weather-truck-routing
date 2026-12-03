import Autocomplete from '@mui/material/Autocomplete'
import CircularProgress from '@mui/material/CircularProgress'
import TextField from '@mui/material/TextField'
import { useEffect, useState } from 'react'
import { searchPlaces } from '../api'
import type { Place } from '../types'

interface Props {
  id: string
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  error?: string
}

const DEBOUNCE_MS = 300

export default function PlaceAutocomplete({ id, label, value, onChange, error }: Props) {
  const [input, setInput] = useState(value?.label ?? '')
  const [options, setOptions] = useState<Place[]>([])
  const [loading, setLoading] = useState(false)
  const [searchError, setSearchError] = useState<string | null>(null)

  const query = input.trim()
  const shouldSearch = query.length >= 3 && query !== value?.label

  // Debounced search; aborts the previous request when the user keeps typing.
  useEffect(() => {
    if (!shouldSearch) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      setLoading(true)
      searchPlaces(query, controller.signal)
        .then((results) => {
          setOptions(results)
          setSearchError(null)
        })
        .catch((e: unknown) => {
          if ((e as Error).name !== 'AbortError') setSearchError((e as Error).message)
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false)
        })
    }, DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [query, shouldSearch])

  const helper = error ?? searchError ?? undefined

  return (
    <Autocomplete
      id={id}
      options={value && !options.some((o) => o.label === value.label) ? [value, ...options] : options}
      value={value}
      onChange={(_, place) => onChange(place)}
      inputValue={input}
      onInputChange={(_, v) => setInput(v)}
      getOptionLabel={(o) => o.label}
      isOptionEqualToValue={(a, b) => a.label === b.label && a.lat === b.lat && a.lon === b.lon}
      filterOptions={(x) => x} // the server already filtered
      loading={loading && shouldSearch}
      noOptionsText={query.length < 3 ? 'Type at least 3 characters' : 'No places found'}
      autoHighlight
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          required
          error={Boolean(error)}
          helperText={helper}
          slotProps={{
            ...params.slotProps,
            input: {
              ...params.slotProps.input,
              endAdornment: (
                <>
                  {loading && shouldSearch ? <CircularProgress color="inherit" size={18} aria-label="Searching places" /> : null}
                  {params.slotProps.input.endAdornment}
                </>
              ),
            },
          }}
        />
      )}
    />
  )
}
