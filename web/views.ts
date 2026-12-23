import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";

type ViewState = { query?: Record<string, any>; job?: string; mode?: string };
type Views = { byDataset: Record<string, ViewState> };
export const useViews = create<Views>()(
  persist(() => ({ byDataset: {} }), {
    name: "dataflow.explore.v1",
    storage: createJSONStorage(() => sessionStorage),
  }),
);
export function remember(key: string, patch: ViewState) {
  useViews.setState(({ byDataset }) => ({
    byDataset: { ...byDataset, [key]: { ...byDataset[key], ...patch } },
  }));
}
