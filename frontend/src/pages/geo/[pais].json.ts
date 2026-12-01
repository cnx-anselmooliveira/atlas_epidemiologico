// Repasse da geometria das regiões de um país: o navegador pede ao site e o site pede ao backend
// (/geo/{pais}) pela URL interna, então o navegador nunca fala com a API. Só países com geometria na
// API (o Brasil usa o arquivo estático do site).
import type { APIRoute } from 'astro';

import { GEO_NA_API } from '../../lib/geo';
import { opcoesDoAmbiente } from '../../lib/server/http';

const sem = (texto: string, status: number) => new Response(texto, { status, headers: { 'cache-control': 'no-store' } });

export const GET: APIRoute = async ({ params }) => {
	const pais = params.pais ?? '';
	if (!GEO_NA_API.includes(pais)) return sem('não encontrada', 404);
	const { baseUrl, timeoutMs } = await opcoesDoAmbiente();
	try {
		const resposta = await fetch(new URL(`/geo/${encodeURIComponent(pais)}`, baseUrl), { signal: AbortSignal.timeout(timeoutMs) });
		if (resposta.status === 404) return sem('não encontrada', 404);
		if (!resposta.ok) return sem('indisponível', 503);
		return new Response(await resposta.arrayBuffer(), {
			status: 200,
			// as fronteiras quase nunca mudam: uma hora no navegador
			headers: { 'content-type': 'application/geo+json', 'cache-control': 'public, max-age=3600' },
		});
	} catch {
		return sem('indisponível', 503);
	}
};
