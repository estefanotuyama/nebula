import { createContext, useContext } from "react";

export type AppShellContextValue = { openSidebar: () => void };

export const AppShellContext = createContext<AppShellContextValue>({ openSidebar: () => undefined });

export function useAppShell(): AppShellContextValue {
  return useContext(AppShellContext);
}
