"use client";

import { useRouter } from "next/navigation";

import { useAuth } from "@/lib/auth-context";
import styles from "./TopBar.module.css";

export function TopBar() {
  const router = useRouter();
  const { user, logout } = useAuth();

  const handleLogout = async () => {
    await logout();
    router.replace("/login");
  };

  return (
    <header className={styles.bar}>
      <div className={styles.left}>
        <span className={styles.mark}>◧</span>
        <span className={styles.brand}>Quantal</span>
      </div>
      <div className={styles.right}>
        <span className={styles.email}>{user?.email}</span>
        <button className={styles.logout} onClick={handleLogout}>
          Sign out
        </button>
      </div>
    </header>
  );
}
