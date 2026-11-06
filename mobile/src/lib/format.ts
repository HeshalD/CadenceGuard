/** "Nov 6, 10:42 PM" in the phone's own locale and time zone. */
export function when(iso: string | null | undefined): string {
  if (!iso) return ''
  return new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}
