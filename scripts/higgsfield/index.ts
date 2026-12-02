// Ejemplo de la API de Higgsfield con el SDK oficial: un video de Seedance 2.5.
// Hace una generación que se cobra. Las credenciales se leen de .env.local (HF_CREDENTIALS = "key-id:key-secret"),
// nunca se imprimen y el SDK solo funciona en el servidor.
//
//   node --env-file=.env.local scripts/higgsfield/index.ts
import { config, higgsfield, HiggsfieldError, NotEnoughCreditsError } from '@higgsfield/client/v2';

const MODELO = 'bytedance/seedance-2.5/text-to-video';

async function main(): Promise<number> {
  if (!process.env.HF_CREDENTIALS) {
    console.error('Falta HF_CREDENTIALS en .env.local (formato key-id:key-secret).');
    return 2;
  }
  // El SDK deja de esperar a los 5 min por defecto; un video de Seedance puede tardar más.
  config({ credentials: process.env.HF_CREDENTIALS, maxPollTime: 20 * 60_000, pollInterval: 5_000 });

  const inicio = Date.now();
  const result = await higgsfield.subscribe(MODELO, {
    input: { prompt: 'A cinematic scene at sunset', duration: 5, resolution: '720p', aspect_ratio: '16:9' },
    withPolling: true,
  });
  const segundos = Math.round((Date.now() - inicio) / 1000);

  // subscribe resuelve con el último estado: solo "completed" con video es un éxito.
  const estado: string = result.status;
  if (estado === 'completed' && result.video?.url) {
    console.log(`Video listo en ${segundos} s (solicitud ${result.request_id}):`);
    console.log(result.video.url);
    return 0;
  }
  const motivos: Record<string, string> = {
    failed: 'la generación falló',
    nsfw: 'la moderación rechazó la solicitud o el resultado',
    canceled: 'la solicitud fue cancelada',
  };
  console.error(`Sin video: ${motivos[estado] ?? `estado "${estado}"`} (solicitud ${result.request_id}).`);
  return 1;
}

main()
  .then((code) => process.exit(code))
  .catch((err) => {
    if (err instanceof NotEnoughCreditsError) console.error('Saldo insuficiente en la cuenta de la API de Higgsfield.');
    else if (err instanceof HiggsfieldError) console.error(`Error de Higgsfield: ${err.name}: ${err.message}`);
    else console.error(err instanceof Error ? err.message : err);
    process.exit(1);
  });
