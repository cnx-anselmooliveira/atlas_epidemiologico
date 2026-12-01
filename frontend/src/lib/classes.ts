// Faixas de incidência anual (casos prováveis por 100 mil habitantes) do mapa: 6 classes fixas,
// para que cores signifiquem o mesmo valor em qualquer ano. 300+ é o limiar de incidência alta
// usado pelo Ministério da Saúde.

export const LIMITES_INCIDENCIA = [50, 100, 300, 500, 1000] as const;

export interface Faixa {
	/** 1..6 (classe --viz-map-N) */
	classe: number;
	min: number;
	max: number | null;
	rotulo: string;
}

function faixas(limites: readonly number[]): readonly Faixa[] {
	return [0, ...limites].map((min, i) => {
		const max = limites[i] ?? null;
		const br = (n: number) => n.toLocaleString('pt-BR');
		return { classe: i + 1, min, max, rotulo: max === null ? `${br(min)}+` : `${br(min)}–${br(max)}` };
	});
}

export const FAIXAS: readonly Faixa[] = faixas(LIMITES_INCIDENCIA);

export function classeDaIncidencia(valor: number): number {
	return FAIXAS.findLast((f) => valor >= f.min)?.classe ?? 1;
}

// Incidência semanal (telas de sazonalidade e evolução): as mesmas 6 cores, com limites ~1/52 dos
// anuais (300/ano ≈ 5,8/semana). Fixos, então a cor significa o mesmo em qualquer semana e ano.
export const LIMITES_INCIDENCIA_SEMANAL = [1, 2, 5, 10, 20] as const;
export const FAIXAS_SEMANAIS: readonly Faixa[] = faixas(LIMITES_INCIDENCIA_SEMANAL);

export function classeDaIncidenciaSemanal(valor: number): number {
	return FAIXAS_SEMANAIS.findLast((f) => valor >= f.min)?.classe ?? 1;
}
