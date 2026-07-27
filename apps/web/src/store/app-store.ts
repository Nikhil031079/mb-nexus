import { create } from "zustand";

interface Workspace {
  id: string;
  name: string;
}

interface Business {
  id: string;
  name: string;
}

interface AppState {
  isInitialized: boolean;
  isLoading: boolean;
  currentWorkspace: Workspace | null;
  currentBusiness: Business | null;
  setInitialized: (initialized: boolean) => void;
  setLoading: (loading: boolean) => void;
  setCurrentWorkspace: (workspace: Workspace | null) => void;
  setCurrentBusiness: (business: Business | null) => void;
}

const useAppStore = create<AppState>((set) => ({
  isInitialized: false,
  isLoading: true,
  currentWorkspace: null,
  currentBusiness: null,
  setInitialized: (initialized) => set({ isInitialized: initialized }),
  setLoading: (loading) => set({ isLoading: loading }),
  setCurrentWorkspace: (workspace) => set({ currentWorkspace: workspace }),
  setCurrentBusiness: (business) => set({ currentBusiness: business }),
}));

export { useAppStore };
export type { AppState, Workspace, Business };
