"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { TopBar } from "@/components/TopBar";
import { useAuth } from "@/lib/auth-context";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { user, loading } = useAuth();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading || !user) {
    return null;
  }

  return (
    <>
      <TopBar />
      {children}
    </>
  );
}
