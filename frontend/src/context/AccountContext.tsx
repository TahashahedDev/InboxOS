"use client";

import {
  createContext,
  useCallback,
  useContext,
  useState,
  type ReactNode,
} from "react";
import type { ConnectedAccount } from "@/types";

interface AccountContextValue {
  /** null means "All Accounts" */
  selectedAccountId: string | null;
  setSelectedAccountId: (id: string | null) => void;
  /** All connected accounts for the user */
  accounts: ConnectedAccount[];
  setAccounts: (accounts: ConnectedAccount[]) => void;
  /** The currently selected ConnectedAccount, or null when viewing All Accounts */
  selectedAccount: ConnectedAccount | null;
}

const AccountContext = createContext<AccountContextValue>({
  selectedAccountId: null,
  setSelectedAccountId: () => {},
  accounts: [],
  setAccounts: () => {},
  selectedAccount: null,
});

export function AccountProvider({ children }: { children: ReactNode }) {
  const [selectedAccountId, setSelectedAccountIdRaw] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<ConnectedAccount[]>([]);

  const setSelectedAccountId = useCallback((id: string | null) => {
    setSelectedAccountIdRaw(id);
  }, []);

  const selectedAccount =
    selectedAccountId != null
      ? (accounts.find((a) => a.id === selectedAccountId) ?? null)
      : null;

  return (
    <AccountContext.Provider
      value={{ selectedAccountId, setSelectedAccountId, accounts, setAccounts, selectedAccount }}
    >
      {children}
    </AccountContext.Provider>
  );
}

export function useAccountContext() {
  return useContext(AccountContext);
}
