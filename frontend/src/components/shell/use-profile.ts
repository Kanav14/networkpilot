"use client";
import { useEffect, useState } from "react";
import { request } from "@/lib/format";

export function useProfileName(): string {
  const [name, setName] = useState("You");
  useEffect(() => {
    request<{ first_name: string }>("/api/settings/career")
      .then((c) => setName(c.first_name || "You"))
      .catch(() => undefined);
  }, []);
  return name;
}
