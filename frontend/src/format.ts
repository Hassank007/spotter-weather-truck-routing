export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return h > 0 ? `${h} h ${m.toString().padStart(2, '0')} min` : `${m} min`
}

export function formatMiles(miles: number): string {
  return `${miles.toLocaleString('en-US', { maximumFractionDigits: miles < 10 ? 1 : 0 })} mi`
}

const formatters = new Map<string, Intl.DateTimeFormat>()

/** "Fri 4 Dec, 8:00 AM CST" in the given IANA time zone. */
export function formatTime(iso: string, timeZone: string, withDate = true): string {
  const key = `${timeZone}|${withDate}`
  let f = formatters.get(key)
  if (!f) {
    f = new Intl.DateTimeFormat('en-US', {
      timeZone,
      weekday: withDate ? 'short' : undefined,
      month: withDate ? 'short' : undefined,
      day: withDate ? 'numeric' : undefined,
      hour: 'numeric',
      minute: '2-digit',
      timeZoneName: 'short',
    })
    formatters.set(key, f)
  }
  return f.format(new Date(iso))
}

/** Next full hour in the browser's clock, as a datetime-local value. */
export function nextFullHour(now = new Date()): string {
  const d = new Date(now)
  d.setMinutes(0, 0, 0)
  d.setHours(d.getHours() + 1)
  const pad = (n: number) => n.toString().padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`
}
