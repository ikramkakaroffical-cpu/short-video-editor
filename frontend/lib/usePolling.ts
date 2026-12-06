"use client";

import { useEffect } from "react";

/** While `active`, asks the backend once a second (`ask`) and hands each
 * answer to `onAnswer`, or a problem's message to `onError`. Pass functions
 * that don't change between renders (state setters, or useCallback). */
export function usePolling<T>(
  active: boolean,
  ask: () => Promise<T>,
  onAnswer: (answer: T) => void,
  onError: (message: string) => void
) {
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => {
      ask()
        .then(onAnswer)
        .catch((e: Error) => onError(e.message));
    }, 1000);
    return () => clearInterval(timer);
  }, [active, ask, onAnswer, onError]);
}
