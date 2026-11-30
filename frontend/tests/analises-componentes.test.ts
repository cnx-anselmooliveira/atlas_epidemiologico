import { experimental_AstroContainer as AstroContainer } from 'astro/container';
import { describe, expect, it } from 'vitest';

import EndemicChannelChart from '../src/components/EndemicChannelChart.astro';
import FunnelChart from '../src/components/FunnelChart.astro';
import PyramidChart from '../src/components/PyramidChart.astro';
import BarRaceChart from '../src/components/BarRaceChart.astro';
import TimelineMap from '../src/components/TimelineMap.astro';
import { rankingAnual } from '../src/lib/ranking';
import { criarReproducao } from '../src/lib/reproducao';
import HeatmapChart from '../src/components/HeatmapChart.astro';
import { canalEndemico } from '../src/lib/canal';
import RidgelineChart from '../src/components/RidgelineChart.astro';

const container = await AstroContainer.create();

/** JSON embutido no <script data-…> do componente. */
function dadosDe(html: string, atributo: string) {
	const m = html.match(new RegExp(`<script[^>]*${atributo}[^>]*>([\\s\\S]*?)</script>`));
	return JSON.parse(m![1]);
}

describe('HeatmapChart', () => {
	const props = {
		titulo: 'Incidência por semana — 2024',
		regioes: [
			{ uf: 'AC', nome: 'Acre' },
			{ uf: 'SP', nome: 'São Paulo' },
		],
		celulas: [
			{ uf: 'SP', semana: 1, incidencia: 3.25, casos: 30 },
			{ uf: 'SP', semana: 2, incidencia: 12, casos: 120 },
			{ uf: 'AC', semana: 1, incidencia: 0.5, casos: 2 },
		],
		rotuloCasos: 'Casos prováveis',
		rotuloRegiao: 'UF',
	};

	it('tabela com uma linha por região na ordem dada e uma coluna por semana', async () => {
		const html = await container.renderToString(HeatmapChart, { props });
		expect(html.indexOf('Acre')).toBeLessThan(html.indexOf('São Paulo'));
		expect(html).toContain('SE 1');
		expect(html).toContain('SE 2');
		expect(html).toContain('3,3'); // incidência formatada na tabela
		// célula ausente (AC, semana 2) vira zero, não some
		expect(dadosDe(html, 'data-heatmap').celulas).toHaveLength(3);
	});

	it('dados do gráfico: índices de semana e região, faixas semanais fixas', async () => {
		const html = await container.renderToString(HeatmapChart, { props });
		const d = dadosDe(html, 'data-heatmap');
		expect(d.regioes).toEqual(['Acre', 'São Paulo']);
		expect(d.semanas).toEqual([1, 2]);
		expect(d.celulas).toContainEqual([1, 1, 12, 120]);
		expect(d.faixas.map((f: { min: number }) => f.min)).toEqual([0, 1, 2, 5, 10, 20]);
		expect(html).toMatch(/aria-label="[^"]*2 regiões × 2 semanas/);
	});
});

describe('EndemicChannelChart', () => {
	// 2016–2025 com incidência 1 a 10; 2026 com 3 semanas, a última em 50 (acima do Q3)
	const serie = [
		...Array.from({ length: 10 }, (_, i) =>
			Array.from({ length: 52 }, (_, s) => ({ epi_year: 2016 + i, epi_week: s + 1, incidence: i + 1 })),
		).flat(),
		...[2, 5, 50].map((inc, s) => ({ epi_year: 2026, epi_week: s + 1, incidence: inc })),
	];

	it('zona da semana mais recente em texto, quatro zonas com rótulo e o período de referência', async () => {
		const html = await container.renderToString(EndemicChannelChart, {
			props: { titulo: 'Canal endêmico — Brasil', canal: canalEndemico(serie, 2026), local: 'o Brasil' },
		});
		expect(html).toMatch(/Na SE 3\/2026, o Brasil está <strong[^>]*>acima do esperado<\/strong>/);
		for (const z of ['Êxito', 'Segurança', 'Alerta', 'Epidemia']) expect(html).toContain(z);
		expect(html).toContain('2016–2025 (10 anos de referência)');
		expect(html).not.toContain('Histórico curto');
		// tabela só com as semanas que já aconteceram
		expect((html.match(/<th scope="row"[^>]*>SE \d+<\/th>/g) ?? []).length).toBe(3);
	});

	it('histórico curto: aviso com o número de anos com casos', async () => {
		const curta = serie.filter((s) => s.epi_year >= 2023);
		const html = await container.renderToString(EndemicChannelChart, {
			props: { titulo: 'Canal', canal: canalEndemico(curta, 2026), local: 'Misiones' },
		});
		expect(html).toContain('Histórico curto: só 3 anos de referência com casos');
	});
});

describe('FunnelChart', () => {
	it('total e proporção sobre a etapa anterior, na ordem das etapas', async () => {
		const etapas = [
			{ rotulo: 'Notificados', valor: 1000 },
			{ rotulo: 'Prováveis', valor: 600 },
			{ rotulo: 'Graves', valor: 3 },
		];
		const html = await container.renderToString(FunnelChart, { props: { titulo: 'Gravidade', etapas } });
		expect(html).toContain('60%'); // 600/1000
		expect(html).toContain('0,5%'); // 3/600
		expect(html.indexOf('Notificados')).toBeLessThan(html.indexOf('Graves'));
		expect(dadosDe(html, 'data-funil').etapas[0]).toEqual(['Notificados', 1000, null]);
	});
});

describe('PyramidChart', () => {
	const faixas = ['<1', '20-49', '65+'];

	it('com sexo: mulheres e homens, % do total, sexo ignorado fora das barras', async () => {
		const html = await container.renderToString(PyramidChart, {
			props: {
				titulo: 'Perfil',
				faixas,
				rotuloCasos: 'Casos prováveis',
				valores: [
					{ faixa: '20-49', sexo: 'F', casos: 50 },
					{ faixa: '20-49', sexo: 'M', casos: 30 },
					{ faixa: '65+', sexo: 'F', casos: 10 },
					{ faixa: '65+', sexo: 'I', casos: 10 },
				],
			},
		});
		expect(html).toContain('Mulheres');
		expect(html).toContain('Homens');
		expect(html).toContain('50%'); // 50 de 100
		expect(html).toContain('10 casos sem sexo informado');
		expect(html).not.toContain('não publica o sexo');
		expect(dadosDe(html, 'data-piramide').faixas).toEqual([
			['<1', 0, 0, 0],
			['20-49', 50, 30, 80],
			['65+', 10, 0, 20],
		]);
	});

	it('sem sexo: barras por faixa com o aviso', async () => {
		const html = await container.renderToString(PyramidChart, {
			props: {
				titulo: 'Perfil',
				faixas: ['De 15 a 24', 'De 25 a 34'],
				rotuloCasos: 'Casos confirmados',
				valores: [
					{ faixa: 'De 15 a 24', sexo: null, casos: 40 },
					{ faixa: 'De 25 a 34', sexo: null, casos: 60 },
				],
			},
		});
		expect(html).toContain('A fonte deste país não publica o sexo');
		expect(html).not.toContain('Mulheres');
		expect(html).toContain('60%');
	});
});

describe('TimelineMap', () => {
	const props = {
		titulo: 'Incidência por semana',
		ano: 2024,
		semana: 12,
		regioes: [
			{ uf: 'SP', nome: 'São Paulo' },
			{ uf: 'MG', nome: 'Minas Gerais' },
		],
		valores: [11, 12, 13].flatMap((s) => [
			{ uf: 'SP', semana: s, incidencia: s, casos: s * 10 },
			{ uf: 'MG', semana: s, incidencia: 30 - s, casos: s },
		]),
		geo: { url: '/geo/brasil.json', nome: 'brasil-uf' },
		manter: { pais: 'br', ano: '2024' },
		rotuloCasos: 'Casos prováveis',
		rotuloRegiao: 'UF',
	};

	it('sem JavaScript: formulário GET com a semana e os parâmetros mantidos, tabela da semana', async () => {
		const html = await container.renderToString(TimelineMap, { props });
		expect(html).toMatch(/<form[^>]*method="get"/);
		expect(html).toMatch(/<input type="hidden" name="pais" value="br"/);
		expect(html).toMatch(/<input type="hidden" name="ano" value="2024"/);
		expect(html).toMatch(/<input type="range" name="semana" min="11" max="13" step="1" value="12"/);
		expect(html).toContain('SE 12/2024');
		// o botão de reprodução só aparece com JavaScript
		expect(html).toMatch(/<button type="button"[^>]*reproduzir[^>]*hidden/);
		// tabela da semana 12, da maior incidência para a menor: MG (18) antes de SP (12)
		expect(html.indexOf('Minas Gerais')).toBeLessThan(html.indexOf('São Paulo'));
	});

	it('mesma escala em todas as semanas (faixas fixas) e todas as semanas no JSON', async () => {
		const html = await container.renderToString(TimelineMap, { props });
		const d = dadosDe(html, 'data-mapa-tempo');
		expect(d.faixas.map((f: { min: number }) => f.min)).toEqual([0, 1, 2, 5, 10, 20]);
		expect(Object.keys(d.porSemana)).toEqual(['11', '12', '13']);
		expect(d.porSemana['13']).toContainEqual([0, 13, 130]);
	});

	it('sem geometria: aviso e só a tabela', async () => {
		const html = await container.renderToString(TimelineMap, { props: { ...props, geo: null } });
		expect(html).toContain('O mapa deste país ainda não está disponível');
		expect(html).not.toContain('ds-figure__plot');
	});
});

describe('BarRaceChart', () => {
	const ranking = rankingAnual(
		[
			{ uf: 'SP', epi_year: 2023, incidence: 50, casos: 500 },
			{ uf: 'MG', epi_year: 2023, incidence: 80, casos: 300 },
			{ uf: 'SP', epi_year: 2024, incidence: 900, casos: 9000 },
			{ uf: 'MG', epi_year: 2024, incidence: 400, casos: 4000 },
		],
		(uf) => ({ SP: 'São Paulo', MG: 'Minas Gerais' })[uf]!,
	);

	it('tabela do ano com posição, formulário GET do ano e os anos no JSON', async () => {
		const html = await container.renderToString(BarRaceChart, {
			props: { titulo: 'Ranking', ranking, ano: 2024, manter: { pais: 'br' }, rotuloCasos: 'Casos', rotuloRegiao: 'UF' },
		});
		expect(html).toMatch(/<input type="range" name="ano" min="2023" max="2024" step="1" value="2024"/);
		expect(html.indexOf('1º')).toBeLessThan(html.indexOf('2º'));
		expect(html.indexOf('São Paulo')).toBeLessThan(html.indexOf('Minas Gerais'));
		expect(dadosDe(html, 'data-corrida').porAno['2023'][0][0]).toBe('Minas Gerais');
	});
});

describe('reprodução', () => {
	function relogio() {
		let fn: (() => void) | null = null;
		return {
			agendador: { iniciar: (f: () => void) => ((fn = f), 1), parar: () => (fn = null) },
			passo: () => fn?.(),
			get ativo() {
				return fn !== null;
			},
		};
	}

	it('não começa sozinha; avança um quadro por passo e para no último', () => {
		const r = relogio();
		const vistos: number[] = [];
		const rep = criarReproducao({ total: 3, aoMudar: (i) => vistos.push(i), agendador: r.agendador });
		expect(rep.tocando).toBe(false);
		rep.tocar();
		r.passo();
		r.passo();
		expect(vistos).toEqual([1, 2]);
		expect(rep.tocando).toBe(false);
		expect(r.ativo).toBe(false);
	});

	it('pausa e retoma; no último quadro, tocar recomeça do primeiro', () => {
		const r = relogio();
		const vistos: number[] = [];
		const estados: boolean[] = [];
		const rep = criarReproducao({
			total: 4,
			inicio: 3,
			aoMudar: (i) => vistos.push(i),
			aoTocar: (t) => estados.push(t),
			agendador: r.agendador,
		});
		rep.tocar();
		expect(vistos).toEqual([0]);
		r.passo();
		rep.pausar();
		r.passo(); // pausada: nada muda
		expect(vistos).toEqual([0, 1]);
		expect(estados).toEqual([true, false]);
		rep.alternar();
		expect(rep.tocando).toBe(true);
	});
});

describe('RidgelineChart', () => {
	const temporadas = [
		{ ano: 2023, semanas: [[1, 10], [2, 40], [3, 20]] as const },
		{ ano: 2024, semanas: [[1, 50], [2, 30], [3, 90]] as const },
	];

	it('tabela com o pico e o total de cada ano, o destaque marcado', async () => {
		const html = await container.renderToString(RidgelineChart, {
			props: { titulo: 'Temporadas', temporadas, destaque: 2024, rotuloCasos: 'Casos prováveis' },
		});
		expect(html).toContain('2024 (destaque)');
		expect(html).toContain('SE 3'); // pico de 2024
		expect(html).toContain('SE 2'); // pico de 2023
		expect(html).toContain('170'); // total de 2024
		expect(html.indexOf('2024 (destaque)')).toBeLessThan(html.indexOf('>2023<'));
	});

	it('legenda com o ano em destaque e os outros anos; anos em ordem no JSON', async () => {
		const html = await container.renderToString(RidgelineChart, {
			props: { titulo: 'Temporadas', temporadas: [...temporadas].reverse(), destaque: 2023, rotuloCasos: 'Casos' },
		});
		expect(html).toContain('Outros anos');
		expect(dadosDe(html, 'data-cristas').temporadas.map((t: { ano: number }) => t.ano)).toEqual([2023, 2024]);
	});
});
