import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { ThemeProvider } from "next-themes"
import { Toaster, TooltipProvider } from "@unicron/ui"
import "./index.css"
import { App } from "./App"
import { StoreProvider } from "./store"

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {/* next-themes toggles `.dark` on <html>: graphite when dark, stone when light. */}
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      <TooltipProvider>
        <StoreProvider>
          <App />
          <Toaster />
        </StoreProvider>
      </TooltipProvider>
    </ThemeProvider>
  </StrictMode>,
)
