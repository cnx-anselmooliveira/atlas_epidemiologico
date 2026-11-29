import { describe, expect, it } from 'vitest';

import { INDICADORES, faixasDe, nivelDe, piorNivel, qualidadePorAno, qualidadePorUf, resumir } from '../src/lib/qualidade';
import type { SemanaUf } from '../src/lib/server/gold';

function semana(parcial: Partial<SemanaUf>): SemanaUf {
	return {
		uf: 'SP',
		week_start: '2024-01-07',
		epi_year: 2024,
		epi_week: 1,
		notified_cases: 100,
		probable_cases: 70,
		confirmed_cases: 60,
		alarm_cases: 0,
		severe_cases: 0,
		deaths: 0,
		population: 1000,
		incidence: 0,
		gold_generated_at: '2026-11-17T00:00:00Z',
		discarded_cases: 30,
		inconclusive_cases: 0,
		investigation_cases: 0,
		other_cases: 0,
		date_fallback_cases: 0,
		place_fallback_cases: 0,
		...parcial,
	};
}

describe('faixas', () => {
	const limites = [5, 10, 20] as const;

	it('limite inferior incluído na faixa de cima', () => {
		expect(nivelDe(0, limites)).toBe('green');
		expect(nivelDe(4.94, limites)).toBe('green');
		expect(nivelDe(4.96, limites)).toBe('yellow'); // exibido como 5,0%
		expect(nivelDe(5, limites)).toBe('yellow');
		expect(nivelDe(10, limites)).toBe('orange');
		expect(nivelDe(20, limites)).toBe('red');
		expect(nivelDe(NaN, limites)).toBe('insufficient_history');
	});

	it('rótulos pt-BR das quatro faixas', () => {
		const uf = INDICADORES.find((i) => i.id === 'uf-ausente')!;
		expect(faixasDe(uf).map((f) => f.texto)).toEqual(['< 0,5%', '0,5–1%', '1–2%', '≥ 2%']);
	});

	it('pior nível ignora sem dado', () => {
		expect(piorNivel(['green', 'insufficient_history', 'orange', 'yellow'])).toBe('orange');
		expect(piorNivel(['insufficient_history'])).toBe('insufficient_history');
	});
});

describe('resumo', () => {
	it('percentual sobre as notificações e faixa por indicador', () => {
		const r = resumir([semana({ investigation_cases: 6 }), semana({ date_fallback_cases: 6, notified_cases: 100 })]);
		expect(r.notificacoes).toBe(200);
		expect(r.pct['sem-classificacao']).toBe(3);
		expect(r.nivel['sem-classificacao']).toBe('green');
		expect(r.pct['data-substituida']).toBe(3);
		expect(r.nivel['data-substituida']).toBe('yellow');
		expect(r.pior).toBe('yellow');
		expect(r.disponivel).toBe(true);
	});

	it('backend sem as colunas de qualidade: indisponível, sem inventar zero', () => {
		const antiga = semana({});
		delete antiga.investigation_cases;
		const r = resumir([antiga]);
		expect(r.disponivel).toBe(false);
		expect(r.pct['sem-classificacao']).toBeNaN();
		expect(r.pior).toBe('insufficient_history');
	});

	it('semanas sem notificação', () => {
		const r = resumir([semana({}), semana({ notified_cases: 0, probable_cases: 0, discarded_cases: 0 })]);
		expect(r.semanasSemNotificacao).toBe(1);
		expect(r.semanas).toBe(2);
	});

	it('por ano em ordem e por UF da pior para a melhor', () => {
		const linhas = [
			semana({ epi_year: 2025 }),
			semana({ epi_year: 2024 }),
			semana({ uf: 'AC', place_fallback_cases: 5, population_origin: 'extrapolado' }),
		];
		expect(qualidadePorAno(linhas).map((a) => a.ano)).toEqual([2024, 2025]);
		const ufs = qualidadePorUf(linhas);
		expect(ufs.map((u) => u.uf)).toEqual(['AC', 'SP']);
		expect(ufs[0].pior).toBe('red');
		expect(ufs[0].origemPopulacao).toBe('extrapolado');
	});
});
