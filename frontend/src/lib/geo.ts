// Geometria das regiões de cada país para os mapas: URL do GeoJSON (propriedade `name` = código da
// região) e o nome com que o ECharts registra o mapa. O Brasil é um asset do build; a Argentina vem
// da API, repassada pelo site em /geo/ar.json.
import geoBrasil from '../assets/geo/brasil-uf.json?url';

export interface GeoPais {
	url: string;
	nome: string;
}

/** Países cuja geometria vem da API (rota /geo/{pais} do backend). */
export const GEO_NA_API: readonly string[] = ['ar'];

export function geoDoPais(codigo: string): GeoPais | null {
	if (codigo === 'br') return { url: geoBrasil, nome: 'brasil-uf' };
	return GEO_NA_API.includes(codigo) ? { url: `/geo/${codigo}.json`, nome: `regioes-${codigo}` } : null;
}
