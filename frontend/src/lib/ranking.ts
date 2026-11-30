// Ranking anual de incidência das regiões: para cada ano, as regiões da maior para a menor
// incidência, com a posição (empates pela ordem do nome, para a posição ser estável).

export interface AnoRegiao {
	uf: string;
	epi_year: number;
	incidence: number;
	casos: number;
}

export interface PosicaoRanking extends AnoRegiao {
	posicao: number;
	nome: string;
}

export function rankingAnual(linhas: readonly AnoRegiao[], nomeDe: (uf: string) => string): Map<number, PosicaoRanking[]> {
	const porAno = new Map<number, AnoRegiao[]>();
	for (const l of linhas) porAno.set(l.epi_year, [...(porAno.get(l.epi_year) ?? []), l]);
	const ranking = new Map<number, PosicaoRanking[]>();
	for (const ano of [...porAno.keys()].sort((a, b) => a - b)) {
		const ordenadas = porAno
			.get(ano)!
			.map((l) => ({ ...l, nome: nomeDe(l.uf) }))
			.sort((a, b) => b.incidence - a.incidence || a.nome.localeCompare(b.nome, 'pt-BR'));
		ranking.set(
			ano,
			ordenadas.map((l, i) => ({ ...l, posicao: i + 1 })),
		);
	}
	return ranking;
}
