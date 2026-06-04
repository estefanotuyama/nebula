/* v4 reskin: star-field removed. No-op kept so existing imports/props don't break. */
type Region = "full" | "sides"

type StarFieldProps = {
    count?: number
    seed?: number
    opacityScale?: number
    region?: Region
    sidesPad?: number
}

// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function StarField(_props: StarFieldProps) {
    return null
}
