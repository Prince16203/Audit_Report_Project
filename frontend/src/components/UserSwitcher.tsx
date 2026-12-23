"use client";

import { useEffect, useRef } from "react";
import { DEV_USERS, getDevUser, setDevUser } from "@/lib/api";

export default function UserSwitcher() {
  const ref = useRef<HTMLSelectElement>(null);

  useEffect(() => {
    if (ref.current) ref.current.value = getDevUser() ?? DEV_USERS[0];
  }, []);

  return (
    <label className="flex items-center gap-2 text-xs text-slate-500">
      Dev user
      <select
        ref={ref}
        defaultValue={DEV_USERS[0]}
        onChange={(e) => {
          setDevUser(e.target.value);
          window.location.reload();
        }}
        className="rounded border border-slate-300 bg-white px-2 py-1 text-sm text-slate-900"
      >
        {DEV_USERS.map((u) => (
          <option key={u} value={u}>
            {u}
          </option>
        ))}
      </select>
    </label>
  );
}