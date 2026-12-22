import { useEffect } from "react";

/** Browser tab title "GES05 · SunOwl"; an undefined title leaves the current one. */
export function usePageTitle(title: string | undefined): void {
  useEffect(() => {
    if (title) document.title = `${title} · SunOwl`;
  }, [title]);
}
