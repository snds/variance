import { useEffect, useState } from "react"

// Hash routes, so the app works from any folder with no server rewrites:
//   #/library  #/queue  #/icon/<name>  #/icon/<name>/fit  #/style  #/proof  #/export  #/import
export type Route =
  | { view: "library" | "queue" | "style" | "proof" | "export" | "import" }
  | { view: "icon"; name: string; fit: boolean }

export function parse(hash: string): Route {
  const p = hash.replace(/^#\/?/, "").split("/").filter(Boolean)
  if (p[0] === "icon" && p[1]) return { view: "icon", name: p[1], fit: p[2] === "fit" }
  const v = p[0] as Route["view"]
  return ["library", "queue", "style", "proof", "export", "import"].includes(v) ? ({ view: v } as Route) : { view: "library" }
}

export const go = (to: string) => { location.hash = to }
export const href = (to: string) => "#" + to

export function useRoute() {
  const [r, setR] = useState(() => parse(location.hash))
  useEffect(() => {
    const on = () => setR(parse(location.hash))
    window.addEventListener("hashchange", on)
    return () => window.removeEventListener("hashchange", on)
  }, [])
  return r
}
