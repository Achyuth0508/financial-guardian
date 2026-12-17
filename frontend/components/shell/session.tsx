"use client";
import { createContext, useContext } from "react";
import type { Me } from "@/lib/types";

const SessionContext = createContext<Me | null>(null);

export function SessionProvider({ me, children }: { me: Me; children: React.ReactNode }) {
  return <SessionContext.Provider value={me}>{children}</SessionContext.Provider>;
}

export function useMe(): Me {
  const me = useContext(SessionContext);
  if (!me) throw new Error("useMe must be used inside SessionProvider");
  return me;
}

/** UI hint only; the API enforces every permission independently. */
export function useCan(permission: string): boolean {
  return useMe().permissions.includes(permission);
}
