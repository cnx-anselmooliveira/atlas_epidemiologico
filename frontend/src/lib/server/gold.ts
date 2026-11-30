// Camada de dados do servidor: chama a API gold pela URL interna (API_INTERNAL_URL).
// Só pode ser importada no frontmatter das páginas; o ESLint bloqueia o import em <script>.
//
// - paginação: limit=1000 até vir uma página incompleta
// - timeout por chamada: BACKEND_TIMEOUT_MS
// - rede, timeout ou 5xx → BackendUnavailableError (a página responde 503)

import { type OpcoesCliente, criarPaginador, opcoesDoAmbiente } from './http';

// os tipos e erros abaixo continuam disponíveis aqui para quem já importa de gold
export { BackendUnavailableError, PAGINA } from './http';
export type { OpcoesCliente } from './http';

export interface SemanaBrasil {
	week_start: string; // AAAA-MM-DD, domingo que inicia a semana epidemiológica
	epi_year: number;
	epi_week: number;
	notified_cases: number;
	probable_cases: number;
	confirmed_cases: number;
	alarm_cases: number;
	severe_cases: number;
	deaths: number;
	population: number;
	incidence: number; // por 100 mil habitantes
	gold_generated_at: string; // ISO 8601
	// qualidade do dado (opcionais: um backend anterior à página de qualidade não as devolve)
	discarded_cases?: number;
	inconclusive_cases?: number;
	investigation_cases?: number; // sem classificação final
	other_cases?: number; // código de classificação fora do dicionário
	date_fallback_cases?: number; // data de notificação no lugar do início dos sintomas
	place_fallback_cases?: number; // UF de notificação no lugar da UF de residência
	population_year?: number;
}

export type OrigemPopulacao = 'censo' | 'estimativa' | 'interpolado' | 'extrapolado';

export interface SemanaUf extends SemanaBrasil {
	uf: string;
	population_origin?: OrigemPopulacao | null;
}

// --- rotas por país (/gold/{pais}/…): as colunas de casos seguem a fonte de cada país
// (probable_cases no Brasil, confirmed_cases na Argentina); quem lê usa a coluna do registro de países.

/** Semana do país inteiro ou de uma região (`uf`), com as contagens que a fonte publica. */
export interface SemanaPais {
	uf?: string;
	week_start: string;
	epi_year: number;
	epi_week: number;
	population: number;
	incidence: number;
	gold_generated_at: string;
	probable_cases?: number;
	confirmed_cases?: number;
	notified_cases?: number;
	alarm_cases?: number;
	severe_cases?: number;
	deaths?: number;
}

/** Região × ano (soma das semanas). */
export interface AnoRegiaoPais {
	uf: string;
	epi_year: number;
	weeks: number;
	population: number;
	incidence: number;
	probable_cases?: number;
	confirmed_cases?: number;
	notified_cases?: number;
	alarm_cases?: number;
	severe_cases?: number;
	deaths?: number;
	case_fatality_pct?: number | null;
	gold_generated_at: string;
}

/** Perfil: ano × região × sexo × faixa etária (sexo nulo quando a fonte não publica). */
export interface PerfilPais {
	epi_year: number;
	uf: string | null;
	sex: 'F' | 'M' | 'I' | null;
	age_band: string;
	age_group_code?: string;
	probable_cases?: number;
	confirmed_cases?: number;
	alarm_cases?: number;
	severe_cases?: number;
	deaths?: number;
}

/**
 * Linhas de um país com os casos da fonte dele também em `probable_cases`, a coluna que as
 * agregações de lib/series.ts somam. No Brasil não muda nada; na Argentina, `probable_cases`
 * passa a valer os casos confirmados (os rótulos da página dizem qual é a definição).
 */
export function comCasos<T extends { probable_cases?: number; confirmed_cases?: number }>(
	linhas: readonly T[],
	coluna: 'probable_cases' | 'confirmed_cases',
): (T & { probable_cases: number })[] {
	return linhas.map((l) => ({ ...l, probable_cases: l[coluna] ?? 0 }));
}

export function criarClienteGold(opcoes: OpcoesCliente) {
	const { tudo } = criarPaginador(opcoes);

	return {
		/** Rotas de um país disponível (`br`, `ar`). */
		pais: (pais: string) => {
			const p = `/gold/${encodeURIComponent(pais)}`;
			return {
				/** Série semanal do país inteiro. */
				serie: () => tudo<SemanaPais>(`${p}/casos-semanal`),
				/** Série semanal de uma região. */
				serieRegiao: (regiao: string) => tudo<SemanaPais>(`${p}/casos-regiao-semanal`, { regiao }),
				/** Todas as regiões, semanas de um ano (ou de todos). */
				regioes: (ano?: number) => tudo<SemanaPais>(`${p}/casos-regiao-semanal`, ano ? { epi_year: ano } : {}),
				/** Totais anuais por região (de um ano ou de todos). */
				anual: (ano?: number) => tudo<AnoRegiaoPais>(`${p}/casos-regiao-anual`, ano ? { epi_year: ano } : {}),
				/** Perfil do ano (de uma região ou de todas). */
				perfil: (ano: number, regiao?: string) =>
					tudo<PerfilPais>(`${p}/perfil`, regiao ? { epi_year: ano, regiao } : { epi_year: ano }),
			};
		},
		/** Série semanal do Brasil (soma das UFs), da primeira à última semana. */
		serieBrasil: () => tudo<SemanaBrasil>('/gold/casos-provaveis-brasil-semanal'),
		/** Série semanal de uma UF. */
		serieUf: (uf: string) => tudo<SemanaUf>('/gold/casos-provaveis-uf-semanal', { uf }),
		/** Todas as UFs, semanas de um ano epidemiológico (mapa). */
		ufsDoAno: (ano: number) => tudo<SemanaUf>('/gold/casos-provaveis-uf-semanal', { epi_year: ano }),
	};
}

export type ClienteGold = ReturnType<typeof criarClienteGold>;

let cliente: ClienteGold | undefined;

/** Cliente configurado pelo ambiente (astro:env), criado na primeira chamada. */
export async function gold(): Promise<ClienteGold> {
	if (!cliente) {
		cliente = criarClienteGold(await opcoesDoAmbiente());
	}
	return cliente;
}
