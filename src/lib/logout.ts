'use client';

import { createBrowserClient } from '@supabase/ssr';

/** Cache del usuario que usa el Sidebar para pintar el menú sin esperar a Supabase. */
export const USER_CACHE_KEY = 'sidebar-user-v1';

/**
 * Cierra la sesión y lleva a /login. La usan el pie del menú lateral y el
 * menú del usuario de la barra superior (en el celular es el único visible).
 */
export async function cerrarSesion(router: { push: (href: string) => void; refresh: () => void }): Promise<void> {
  const supabase = createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
  );
  await supabase.auth.signOut();
  // Limpiar cache del rol para que el siguiente login no muestre items del anterior
  try { window.localStorage.removeItem(USER_CACHE_KEY); } catch {}
  router.push('/login');
  router.refresh();
}
