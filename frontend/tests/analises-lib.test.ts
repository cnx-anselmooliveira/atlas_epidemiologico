import { describe, expect, it } from 'vitest';

import { canalEndemico, quantil, zonaDe, type SemanaCanal } from '../src/lib/canal';
import { rankingAnual } from '../src/lib/ranking';
import { ordenarRegioes, semanaDoPico } from '../src/lib/sazonalidade';

/** Série semanal com `semanas` por ano e a incidência dada por f(ano, semana). */
function serie(anos: number[], f: (ano: number, semana: number) => number, semanas = (_: number) => 52): SemanaCanal[] {
	return anos.flatMap((ano) =>
		Array.from({ length: semanas(ano) }, (_, i) => ({ epi_year: ano, epi_week: i + 1, incidence: f(ano, i + 1) })),
	);
}

const intervalo = (a: number, b: number) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

describe('canal endêmico', () => {
	it('quartis com interpolação linear', () => {
		expect(quantil([1, 2, 3, 4], 0.25)).toBe(1.75);
		expect(quantil([1, 2, 3, 4], 0.5)).toBe(2.5);
		expect(quantil([5], 0.75)).toBe(5);
		expect(quantil([], 0.5)).toBe(0);
	});

	it('referência de 2026: os 10 anos anteriores (2016–2025)', () => {
		const c = canalEndemico(serie(intervalo(2000, 2026), (a) => a - 2000), 2026);
		expect(c.anosReferencia).toEqual(intervalo(2016, 2025));
		expect(c.insuficiente).toBe(false);
		// incidência de 2016..2025 = 16..25 → mediana 20,5; 2026 vale 26 → acima do Q3
		expect(c.pontos[0].q2).toBe(20.5);
		expect(c.ultima?.zona).toBe('epidemia');
	});

	it('semana 53 só em parte dos anos: referência reduzida', () => {
		// referência de 2026 = 2016–2025 (2015 fica de fora); a semana 53 só em 2016 e 2020
		const com53 = new Set([2020, 2016, 2015]);
		const c = canalEndemico(serie(intervalo(2015, 2026), () => 1, (a) => (com53.has(a) ? 53 : 52)), 2026);
		const s53 = c.pontos.find((p) => p.semana === 53)!;
		expect(s53.nRef).toBe(2);
		expect(s53.referenciaReduzida).toBe(true);
		expect(c.pontos[0].referenciaReduzida).toBe(false);
	});

	it('histórico curto: menos de 5 anos com casos é referência insuficiente', () => {
		const c = canalEndemico(
			serie(intervalo(2018, 2026), (a) => ([2020, 2023, 2024, 2025].includes(a) ? 3 : 0)),
			2026,
		);
		expect(c.anosComCasos).toBe(4);
		expect(c.insuficiente).toBe(true);
	});

	it('zonas pelos quartis', () => {
		expect(zonaDe(0.5, 1, 2, 3)).toBe('exito');
		expect(zonaDe(2, 1, 2, 3)).toBe('seguranca');
		expect(zonaDe(3, 1, 2, 3)).toBe('alerta');
		expect(zonaDe(3.1, 1, 2, 3)).toBe('epidemia');
	});

	it('semanas futuras do ano exibido sem valor', () => {
		const c = canalEndemico(serie(intervalo(2015, 2026), () => 1, (a) => (a === 2026 ? 10 : 52)), 2026);
		expect(c.ultima?.semana).toBe(10);
		expect(c.pontos[20].valor).toBeNull();
		expect(c.pontos[20].zona).toBeNull();
	});
});

describe('sazonalidade', () => {
	it('pico na maior incidência; empate na semana mais cedo; sem casos, sem pico', () => {
		expect(semanaDoPico([{ uf: 'SP', epi_week: 3, incidence: 5 }, { uf: 'SP', epi_week: 9, incidence: 8 }])).toBe(9);
		expect(semanaDoPico([{ uf: 'SP', epi_week: 12, incidence: 8 }, { uf: 'SP', epi_week: 4, incidence: 8 }])).toBe(4);
		expect(semanaDoPico([{ uf: 'SP', epi_week: 1, incidence: 0 }])).toBeNull();
	});

	it('ordem pelo pico (quem chega primeiro em cima) e pelo nome', () => {
		const semanas = [
			{ uf: 'RS', epi_week: 20, incidence: 9 },
			{ uf: 'AC', epi_week: 5, incidence: 9 },
			{ uf: 'MG', epi_week: 12, incidence: 9 },
			{ uf: 'AP', epi_week: 1, incidence: 0 },
		];
		const nome = (uf: string) => ({ RS: 'Rio Grande do Sul', AC: 'Acre', MG: 'Minas Gerais', AP: 'Amapá' })[uf]!;
		expect(ordenarRegioes(semanas, nome).map((r) => r.uf)).toEqual(['AC', 'MG', 'RS', 'AP']);
		expect(ordenarRegioes(semanas, nome, 'nome').map((r) => r.uf)).toEqual(['AC', 'AP', 'MG', 'RS']);
	});
});

describe('ranking anual', () => {
	it('da maior para a menor incidência, por ano, com a posição', () => {
		const r = rankingAnual(
			[
				{ uf: 'SP', epi_year: 2024, incidence: 10, casos: 100 },
				{ uf: 'MG', epi_year: 2024, incidence: 30, casos: 90 },
				{ uf: 'SP', epi_year: 2023, incidence: 5, casos: 50 },
			],
			(uf) => uf,
		);
		expect([...r.keys()]).toEqual([2023, 2024]);
		expect(r.get(2024)!.map((p) => [p.posicao, p.uf])).toEqual([
			[1, 'MG'],
			[2, 'SP'],
		]);
	});
});
