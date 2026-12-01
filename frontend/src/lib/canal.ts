// Canal endêmico pelos quartis: para cada semana epidemiológica do ano exibido, o 1º quartil, a
// mediana e o 3º quartil da incidência da mesma semana nos anos de referência (até 10 anos completos
// anteriores ao exibido, todos incluídos). Zonas: êxito (< Q1), segurança (≤ Q2), alerta (≤ Q3) e
// epidemia (> Q3). Com menos de 5 anos de referência com casos, a referência é insuficiente.

export const MAX_ANOS_REFERENCIA = 10;
export const MIN_ANOS_REFERENCIA = 5;

export type Zona = 'exito' | 'seguranca' | 'alerta' | 'epidemia';

export const ROTULO_ZONA: Record<Zona, string> = {
	exito: 'Êxito',
	seguranca: 'Segurança',
	alerta: 'Alerta',
	epidemia: 'Epidemia',
};

/** Texto da zona da semana mais recente. */
export const TEXTO_ZONA: Record<Zona, string> = {
	exito: 'abaixo do esperado',
	seguranca: 'dentro do esperado',
	alerta: 'no limite superior do esperado',
	epidemia: 'acima do esperado',
};

export interface SemanaCanal {
	epi_year: number;
	epi_week: number;
	incidence: number;
	casos?: number;
}

export interface PontoCanal {
	semana: number;
	q1: number;
	q2: number;
	q3: number;
	/** Incidência do ano exibido; null nas semanas que ainda não aconteceram. */
	valor: number | null;
	zona: Zona | null;
	/** Anos de referência que têm esta semana (menos que o total na semana 53). */
	nRef: number;
	referenciaReduzida: boolean;
}

export interface Canal {
	ano: number;
	anosReferencia: number[];
	/** Anos de referência com pelo menos um caso. */
	anosComCasos: number;
	insuficiente: boolean;
	pontos: PontoCanal[];
	/** Última semana do ano exibido com dados. */
	ultima: PontoCanal | null;
}

/** Quantil com interpolação linear (o mesmo do Excel e do R tipo 7). */
export function quantil(valores: readonly number[], p: number): number {
	if (!valores.length) return 0;
	const v = [...valores].sort((a, b) => a - b);
	const pos = (v.length - 1) * p;
	const base = Math.floor(pos);
	const resto = pos - base;
	return v[base + 1] !== undefined ? v[base] + resto * (v[base + 1] - v[base]) : v[base];
}

export function zonaDe(valor: number, q1: number, q2: number, q3: number): Zona {
	if (valor < q1) return 'exito';
	if (valor <= q2) return 'seguranca';
	if (valor <= q3) return 'alerta';
	return 'epidemia';
}

/**
 * Canal do `ano` a partir da série semanal da região (todas as semanas de todos os anos).
 * Anos de referência: até 10 anos anteriores ao exibido presentes na série (os anos da série
 * são completos, exceto o último, que é o exibido ou posterior a ele).
 */
export function canalEndemico(serie: readonly SemanaCanal[], ano: number): Canal {
	const anos = [...new Set(serie.map((s) => s.epi_year))].filter((a) => a < ano).sort((a, b) => a - b);
	const anosReferencia = anos.slice(-MAX_ANOS_REFERENCIA);
	const ref = new Set(anosReferencia);
	const porSemana = new Map<number, number[]>();
	const casosPorAno = new Map<number, number>();
	const doAno = new Map<number, number>();
	for (const s of serie) {
		if (ref.has(s.epi_year)) {
			const lista = porSemana.get(s.epi_week) ?? [];
			lista.push(s.incidence);
			porSemana.set(s.epi_week, lista);
			casosPorAno.set(s.epi_year, (casosPorAno.get(s.epi_year) ?? 0) + (s.casos ?? s.incidence));
		} else if (s.epi_year === ano) {
			doAno.set(s.epi_week, s.incidence);
		}
	}
	const semanas = Math.max(52, ...doAno.keys(), ...porSemana.keys());
	const pontos: PontoCanal[] = [];
	for (let semana = 1; semana <= semanas; semana++) {
		const valores = porSemana.get(semana) ?? [];
		const [q1, q2, q3] = [0.25, 0.5, 0.75].map((p) => quantil(valores, p));
		const valor = doAno.get(semana) ?? null;
		pontos.push({
			semana,
			q1,
			q2,
			q3,
			valor,
			zona: valor === null ? null : zonaDe(valor, q1, q2, q3),
			nRef: valores.length,
			referenciaReduzida: valores.length < anosReferencia.length,
		});
	}
	const anosComCasos = anosReferencia.filter((a) => (casosPorAno.get(a) ?? 0) > 0).length;
	return {
		ano,
		anosReferencia,
		anosComCasos,
		insuficiente: anosComCasos < MIN_ANOS_REFERENCIA,
		pontos,
		ultima: [...pontos].reverse().find((p) => p.valor !== null) ?? null,
	};
}

/** Ordem do painel: da epidemia ao êxito; referência insuficiente por último. */
export const ORDEM_ZONA: Record<Zona, number> = { epidemia: 0, alerta: 1, seguranca: 2, exito: 3 };
