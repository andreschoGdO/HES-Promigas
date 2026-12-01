import { NextResponse, type NextRequest } from 'next/server';
import { createServerClient } from '@supabase/ssr';
import { getRoleFromEmail, isPathAllowedForRole } from '@/lib/user-role';
import { canAccess, registerPending } from '@/lib/user-allowlist';

// Middleware corre en Node runtime para poder usar supabase-admin
// (service role) al verificar la allowlist de contratistas.
export const runtime = 'nodejs';

/**
 * Middleware de autenticación + autorización:
 *   1. Refresca la sesión (cookies) en cada request
 *   2. Si la ruta requiere auth y no hay sesión → redirige a /login
 *   3. Determina rol por dominio del email (ver lib/user-role.ts):
 *        - admin (gdo/promigas) → acceso total
 *        - user  (otros)        → solo /visitas y /cuenta; resto → redirect a /visitas
 *
 * Excepciones (no requieren auth):
 *   - /login, /auth/callback
 *   - /api/cron/* (Vercel Cron usa CRON_SECRET, ver route.ts)
 *   - /_next/*, /favicon.ico, /icon.svg
 */

const PUBLIC_PATHS = [
  '/login',
  '/auth/callback',
];

export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Rutas estáticas y APIs no se interceptan
  // (las rutas API devuelven sus propios 401 si requieren auth, NUNCA HTML redirects)
  if (
    pathname.startsWith('/_next') ||
    pathname.startsWith('/api/') ||
    pathname === '/favicon.ico' ||
    pathname === '/icon.svg' ||
    // Fuentes y logos de los PDF de actas: los pide el navegador al generar
    // el documento. Son archivos públicos (fuentes de licencia abierta).
    pathname.startsWith('/pdf/') ||
    pathname.endsWith('.svg') ||
    pathname.endsWith('.png')
  ) {
    return NextResponse.next();
  }

  // Escape para desarrollo local antes de configurar Magic Link en Supabase.
  // Pon DISABLE_AUTH=1 en .env.local para deshabilitar el guardia.
  // NO usar en producción.
  if (process.env.DISABLE_AUTH === '1') {
    return NextResponse.next();
  }

  let response = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
          response = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
        },
      },
    },
  );

  const { data: { user } } = await supabase.auth.getUser();

  // Rutas públicas: dejar pasar (pero si ya está autenticado y va a /login, redirigir según rol)
  if (PUBLIC_PATHS.some((p) => pathname.startsWith(p))) {
    if (user && pathname === '/login') {
      const role = getRoleFromEmail(user.email);
      const url = request.nextUrl.clone();
      // Landing por rol:
      //   admin      → dashboard técnico
      //   operativo  → /operaciones (Construcción)
      //   user       → /visitas
      url.pathname = role === 'admin'
        ? '/dashboard'
        : role === 'operativo' ? '/operaciones' : '/visitas';
      return NextResponse.redirect(url);
    }
    return response;
  }

  // Sin sesión → login
  if (!user) {
    const url = request.nextUrl.clone();
    url.pathname = '/login';
    url.searchParams.set('next', pathname);
    return NextResponse.redirect(url);
  }

  // Autorización por rol:
  //   admin      → pasa a cualquier ruta
  //   operativo  → solo Construcción/Inventario/Visitas (verifica prefijos)
  //   user       → solo Visitas + requiere estar en allowlist con enabled=true
  const role = getRoleFromEmail(user.email);

  if (role === 'user') {
    const access = await canAccess(user.email ?? '');
    if (!access.ok) {
      if (access.reason === 'not_listed') {
        await registerPending(user.email ?? '');
      }
      await supabase.auth.signOut();
      const url = request.nextUrl.clone();
      url.pathname = '/login';
      url.searchParams.set('error', access.reason === 'disabled' ? 'disabled' : 'pending');
      return NextResponse.redirect(url);
    }
  }

  // Verificar que el path esté permitido para el rol. Si no, redirect a la
  // ruta principal del rol.
  if (!isPathAllowedForRole(pathname, role)) {
    const url = request.nextUrl.clone();
    url.pathname = role === 'operativo' ? '/operaciones' : '/visitas';
    return NextResponse.redirect(url);
  }

  return response;
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico).*)'],
};
