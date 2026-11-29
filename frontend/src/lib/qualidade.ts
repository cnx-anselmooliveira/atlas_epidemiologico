// Qualidade dos dados do SINAN a partir das colunas de qualidade das golds de casos prováveis.
// Cada indicador é uma fração das notificações (o mesmo denominador em todos) e cai numa de
// quatro faixas fixas, iguais em qualquer ano ou UF: bom, atenção, grave e crítico. Menor é
// melhor em todos. Funções puras, sem rede.

import type { OrigemPopulacao, SemanaBrasil, SemanaUf } from './server/gold';

/** Mesmos nomes do data-level do design system (.ds-alert-level, .ds-alert-strip__cell). */
export type Nivel = 'green' | 'yellow' | 'orange' | 'red';
export type NivelOuSemDado = Nivel | 'insufficient_history';

export const NIVEIS: Record<Nivel, { rotulo: string; badge: string }> = {
	green: { rotulo: 'Bom', badge: 'ds-badge--good' },
	yellow: { rotulo: 'Atenção', badge: 'ds-badge--warning' },
	orange: { rotulo: 'Grave', badge: 'ds-badge--serious' },
	red: { rotulo: 'Crítico', badge: 'ds-badge--critical' },
};
const ORDEM: readonly Nivel[] = ['green', 'yellow', 'orange', 'red'];

export function rotuloNivel(nivel: NivelOuSemDado): string {
	return nivel === 'insufficient_history' ? 'Sem dado' : NIVEIS[nivel].rotulo;
}

type CampoQualidade =
	| 'investigation_cases'
	| 'inconclusive_cases'
	| 'date_fallback_cases'
	| 'place_fallback_cases'
	| 'other_cases';

export interface Indicador {
	id: string;
	campo: CampoQualidade;
	rotulo: string;
	/** Rótulo curto (cabeçalho de tabela e eixo da faixa). */
	curto: string;
	descricao: string;
	/** Limites das faixas em % das notificações: abaixo de [0] é bom, de [2] para cima é crítico. */
	limites: readonly [number, number, number];
}

export const INDICADORES: readonly Indicador[] = [
	{
		id: 'sem-classificacao',
		campo: 'investigation_cases',
		rotulo: 'Sem classificação final',
		curto: 'Sem classificação',
		descricao:
			'Notificações ainda em investigação, sem classificação final. É esperado nas semanas recentes; num ano encerrado, indica investigações que não foram concluídas.',
		limites: [5, 10, 20],
	},
	{
		id: 'inconclusivas',
		campo: 'inconclusive_cases',
		rotulo: 'Encerradas como inconclusivas',
		curto: 'Inconclusivas',
		descricao: 'Notificações encerradas sem confirmar nem descartar a dengue (classificação final 8).',
		limites: [5, 10, 20],
	},
	{
		id: 'data-substituida',
		campo: 'date_fallback_cases',
		rotulo: 'Data dos sintomas substituída',
		curto: 'Data substituída',
		descricao:
			'Notificações sem data de início dos sintomas válida (ausente, posterior à notificação ou mais de 60 dias antes dela), contadas na semana da notificação.',
		limites: [2, 5, 10],
	},
	{
		id: 'uf-ausente',
		campo: 'place_fallback_cases',
		rotulo: 'UF de residência ausente',
		curto: 'UF ausente',
		descricao: 'Notificações sem UF de residência, contadas na UF que notificou.',
		limites: [0.5, 1, 2],
	},
	{
		id: 'fora-do-dicionario',
		campo: 'other_cases',
		rotulo: 'Classificação fora do dicionário',
		curto: 'Fora do dicionário',
		descricao: 'Notificações com código de classificação final que não existe no dicionário do SINAN.',
		limites: [0.1, 0.5, 1],
	},
];

export function nivelDe(pct: number, limites: Indicador['limites']): NivelOuSemDado {
	if (!Number.isFinite(pct)) return 'insufficient_history';
	// classifica o valor com 1 casa, como é exibido: "2,0%" nunca aparece como "< 2%"
	const exibido = Math.round(pct * 10) / 10;
	const i = limites.findIndex((l) => exibido < l);
	return ORDEM[i === -1 ? 3 : i];
}

const pctBr = (n: number) => n.toLocaleString('pt-BR', { maximumFractionDigits: 1 });

/** Rótulos das quatro faixas de um indicador: "< 5%", "5–10%", "10–20%", "≥ 20%". */
export function faixasDe(indicador: Indicador): { nivel: Nivel; rotulo: string; texto: string }[] {
	const [a, b, c] = indicador.limites;
	const textos = [`< ${pctBr(a)}%`, `${pctBr(a)}–${pctBr(b)}%`, `${pctBr(b)}–${pctBr(c)}%`, `≥ ${pctBr(c)}%`];
	return ORDEM.map((nivel, i) => ({ nivel, rotulo: NIVEIS[nivel].rotulo, texto: textos[i] }));
}

/** O pior nível entre os indicadores (para o resumo de uma UF ou de um ano). */
export function piorNivel(niveis: readonly NivelOuSemDado[]): NivelOuSemDado {
	const validos = niveis.filter((n): n is Nivel => n !== 'insufficient_history');
	if (!validos.length) return 'insufficient_history';
	return validos.reduce((pior, n) => (ORDEM.indexOf(n) > ORDEM.indexOf(pior) ? n : pior));
}

type Linha = Pick<SemanaBrasil, 'epi_year' | 'notified_cases' | 'probable_cases'> &
	Partial<Pick<SemanaBrasil, CampoQualidade | 'discarded_cases' | 'confirmed_cases'>>;

export interface ResumoQualidade {
	notificacoes: number;
	provaveis: number;
	descartadas: number;
	confirmadas: number;
	semanas: number;
	semanasSemNotificacao: number;
	/** As colunas de qualidade vieram da API (false com um backend antigo). */
	disponivel: boolean;
	/** % das notificações por indicador (NaN sem notificações ou sem a coluna). */
	pct: Record<string, number>;
	casos: Record<string, number>;
	nivel: Record<string, NivelOuSemDado>;
	pior: NivelOuSemDado;
}

export function resumir(linhas: readonly Linha[]): ResumoQualidade {
	const disponivel = linhas.length > 0 && linhas.every((l) => INDICADORES.every((i) => typeof l[i.campo] === 'number'));
	const soma = (f: (l: Linha) => number | undefined) => linhas.reduce((t, l) => t + (f(l) ?? 0), 0);
	const notificacoes = soma((l) => l.notified_cases);
	const pct: Record<string, number> = {};
	const casos: Record<string, number> = {};
	const nivel: Record<string, NivelOuSemDado> = {};
	for (const ind of INDICADORES) {
		casos[ind.id] = disponivel ? soma((l) => l[ind.campo]) : NaN;
		pct[ind.id] = disponivel && notificacoes > 0 ? (casos[ind.id] / notificacoes) * 100 : NaN;
		nivel[ind.id] = nivelDe(pct[ind.id], ind.limites);
	}
	return {
		notificacoes,
		provaveis: soma((l) => l.probable_cases),
		descartadas: disponivel ? soma((l) => l.discarded_cases) : NaN,
		confirmadas: soma((l) => l.confirmed_cases),
		semanas: linhas.length,
		semanasSemNotificacao: linhas.filter((l) => l.notified_cases === 0).length,
		disponivel,
		pct,
		casos,
		nivel,
		pior: piorNivel(Object.values(nivel)),
	};
}

function agrupar<T, K>(itens: readonly T[], chave: (item: T) => K): Map<K, T[]> {
	const grupos = new Map<K, T[]>();
	for (const item of itens) {
		const k = chave(item);
		const grupo = grupos.get(k);
		if (grupo) grupo.push(item);
		else grupos.set(k, [item]);
	}
	return grupos;
}

export interface QualidadeAno extends ResumoQualidade {
	ano: number;
}

/** Um resumo por ano epidemiológico, do mais antigo ao mais recente. */
export function qualidadePorAno(semanas: readonly Linha[]): QualidadeAno[] {
	const porAno = agrupar(semanas, (s) => s.epi_year);
	return [...porAno.entries()].sort(([a], [b]) => a - b).map(([ano, linhas]) => ({ ano, ...resumir(linhas) }));
}

export interface QualidadeUf extends ResumoQualidade {
	uf: string;
	origemPopulacao: OrigemPopulacao | null;
}

/** Um resumo por UF (linhas de um ano), da pior para a melhor e, no empate, por sigla. */
export function qualidadePorUf(semanas: readonly SemanaUf[]): QualidadeUf[] {
	const porUf = agrupar(semanas, (s) => s.uf);
	const peso = (n: NivelOuSemDado) => (n === 'insufficient_history' ? -1 : ORDEM.indexOf(n));
	return [...porUf.entries()]
		.map(([uf, linhas]) => ({
			uf,
			origemPopulacao: linhas.find((l) => l.population_origin)?.population_origin ?? null,
			...resumir(linhas),
		}))
		.sort((a, b) => peso(b.pior) - peso(a.pior) || a.uf.localeCompare(b.uf));
}

export const ORIGEM_POPULACAO: Record<OrigemPopulacao, string> = {
	censo: 'Censo',
	estimativa: 'Estimativa',
	interpolado: 'Interpolada',
	extrapolado: 'Extrapolada',
};
