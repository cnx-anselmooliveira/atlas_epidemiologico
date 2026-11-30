// Sazonalidade: semana do pico de incidência de cada região no ano e a ordem das regiões pelo pico
// (quem chega primeiro em cima). Empate de pico: a semana mais cedo. Região sem casos no ano: sem
// pico, no fim da lista.

export interface SemanaRegiao {
	uf: string;
	epi_week: number;
	incidence: number;
}

export function semanaDoPico(semanas: readonly SemanaRegiao[]): number | null {
	let pico: SemanaRegiao | null = null;
	for (const s of semanas) {
		if (s.incidence <= 0) continue;
		if (!pico || s.incidence > pico.incidence || (s.incidence === pico.incidence && s.epi_week < pico.epi_week)) pico = s;
	}
	return pico?.epi_week ?? null;
}

export type Ordem = 'pico' | 'nome';

/** Regiões em ordem de pico (padrão) ou de nome, com a semana do pico de cada uma. */
export function ordenarRegioes(
	semanas: readonly SemanaRegiao[],
	nomeDe: (uf: string) => string,
	ordem: Ordem = 'pico',
): { uf: string; nome: string; pico: number | null }[] {
	const porUf = new Map<string, SemanaRegiao[]>();
	for (const s of semanas) porUf.set(s.uf, [...(porUf.get(s.uf) ?? []), s]);
	const regioes = [...porUf.entries()].map(([uf, lista]) => ({ uf, nome: nomeDe(uf), pico: semanaDoPico(lista) }));
	const porNome = (a: { nome: string }, b: { nome: string }) => a.nome.localeCompare(b.nome, 'pt-BR');
	if (ordem === 'nome') return regioes.sort(porNome);
	return regioes.sort((a, b) => (a.pico ?? Infinity) - (b.pico ?? Infinity) || porNome(a, b));
}
