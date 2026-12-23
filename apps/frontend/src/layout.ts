import { create } from 'zustand'

interface LayoutState {
  navigationOpen: boolean
  toggleNavigation: () => void
  closeNavigation: () => void
}

export const useLayout = create<LayoutState>((set) => ({
  navigationOpen: false,
  toggleNavigation: () =>
    set((state) => ({ navigationOpen: !state.navigationOpen })),
  closeNavigation: () => set({ navigationOpen: false }),
}))
