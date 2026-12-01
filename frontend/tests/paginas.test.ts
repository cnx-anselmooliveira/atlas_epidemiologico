// Páginas renderizadas pela Container API contra o backend mock (fixtures: SP, MG, RJ, AC;
// 2018 a 2026, este até a SE 20).
import type { AddressInfo } from 'node:net';

import { experimental_AstroContainer as AstroContainer } from 'astro/container';
import type { AstroComponentFactory } from 'astro/runtime/server/index.js';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import { criarServidor } from '../mock-backend/server.mjs';

// A Argentina fica disponível nestes testes (no registro ela só abre na integração em hml), para as
// telas por país serem testadas nos dois países; o mock tem os dados dela.
vi.mock('../src/data/paises', async (importOriginal) => {
	const orig = await importOriginal<typeof import('../src/data/paises')>();
	const PAISES = orig.PAISES.map((p) => (p.codigo === 'ar' ? { ...p, disponivel: true } : p));
	const porCodigo = new Map(PAISES.map((p) => [p.codigo, p]));
	return {
		...orig,
		PAISES,
		paisPorCodigo: (c: string | null | undefined) => (c ? porCodigo.get(c.toLowerCase() as never) : undefined),
		paisDaUrl: (url: URL) => {
			const p = porCodigo.get((url.searchParams.get('pais') ?? '').toLowerCase() as never);
			return p?.disponivel && p.dados ? p : porCodigo.get('br');
		},
	};
});

const mock = criarServidor();
let base = '';
let container: AstroContainer;
const paginas: Record<string, AstroComponentFactory> = {};

beforeAll(async () => {
	// mesma URL que o vitest.config.ts passou ao astro:env
	const url = new URL(process.env.API_INTERNAL_URL!);
	await new Promise<void>((ok) => mock.listen(Number(url.port), url.hostname, ok));
	base = `http://${url.hostname}:${(mock.address() as AddressInfo).port}`;
	container = await AstroContainer.create();
	for (const nome of [
		'index',
		'serie-historica',
		'mapa',
		'sobre',
		'previsao',
		'qualidade-dos-dados',
		'404',
		'sazonalidade',
		'canal-endemico',
		'gravidade',
		'evolucao',
	]) {
		paginas[nome] = (await import(`../src/pages/${nome}.astro`)).default;
	}
	paginas['modelo'] = (await import('../src/pages/previsao/modelos/[modelo].astro')).default;
});
afterAll(() => new Promise<void>((ok) => mock.close(() => ok())));
afterEach(() => estadoMock({ falhar: false, vazio: false }));

function estadoMock(estado: { falhar?: boolean; vazio?: boolean }) {
	return fetch(`${base}/__mock/estado`, { method: 'POST', body: JSON.stringify(estado) });
}

async function abrir(pagina: string, caminho: string) {
	const resposta = await container.renderToResponse(paginas[pagina], {
		request: new Request(`http://atlas.test${caminho}`),
	});
	return { status: resposta.status, html: await resposta.text() };
}

describe('página inicial', () => {
	it('um cartão por seção, disponíveis com link e destaque', async () => {
		const { status, html } = await abrir('index', '/');
		expect(status).toBe(200);
		for (const id of ['serie-historica', 'mapa', 'previsao', 'qualidade-dos-dados', 'sobre']) {
			expect(html).toContain(`data-secao="${id}" data-status="disponivel"`);
		}
		expect(html).toContain('href="/qualidade-dos-dados"');
		// seção Análises com os quatro cartões
		const analises = html.slice(html.indexOf('id="analises"'));
		for (const id of ['sazonalidade', 'canal-endemico', 'gravidade', 'evolucao']) expect(analises).toContain(`data-secao="${id}"`);
		expect(html).toContain('Casos prováveis em 2026');
		expect(html).toContain('Maior incidência em 2026');
		expect(html).toContain('Data dos sintomas substituída em 2026');
	});

	it('backend fora: cartões continuam, sem destaques, com aviso (200)', async () => {
		await estadoMock({ falhar: true });
		const { status, html } = await abrir('index', '/');
		expect(status).toBe(200);
		expect(html).toContain('Dados temporariamente indisponíveis');
		expect(html).toContain('href="/serie-historica"');
		expect(html).not.toContain('Casos prováveis em 2026');
	});
});

describe('série histórica', () => {
	it('Brasil por padrão, com indicadores e tabelas', async () => {
		const { status, html } = await abrir('serie-historica', '/serie-historica');
		expect(status).toBe(200);
		expect(html).toContain('Casos prováveis por semana — Brasil');
		expect(html).toMatch(/<option value="" selected>\s*Brasil/);
		expect(html).toContain('Casos em 2026');
		expect(html).toContain('até SE 20/2026');
		expect(html).toContain('vs. SE 20/2025');
		expect(html).toContain('2026 (em andamento)');
		expect(html).toContain('12 semanas mais recentes — Brasil');
		const pontos = JSON.parse(html.match(/<script type="application\/json" data-serie>(.*?)<\/script>/)![1]).pontos;
		expect(pontos).toHaveLength(52 * 6 + 53 * 2 + 20); // 2018–2026; 2020 e 2025 têm 53 semanas epidemiológicas
	});

	it('?uf=SP mostra São Paulo selecionado', async () => {
		const { html } = await abrir('serie-historica', '/serie-historica?uf=SP');
		expect(html).toContain('Casos prováveis por semana — São Paulo');
		expect(html).toMatch(/<option value="SP" selected>São Paulo<\/option>/);
		expect(html).not.toContain('não existe');
	});

	it('?uf=XX volta para o Brasil e avisa', async () => {
		const { status, html } = await abrir('serie-historica', '/serie-historica?uf=XX');
		expect(status).toBe(200);
		expect(html).toContain('A UF “XX” não existe');
		expect(html).toContain('Casos prováveis por semana — Brasil');
	});

	it('backend fora: 503 com mensagem', async () => {
		await estadoMock({ falhar: true });
		const { status, html } = await abrir('serie-historica', '/serie-historica');
		expect(status).toBe(503);
		expect(html).toContain('Dados temporariamente indisponíveis');
		expect(html).not.toContain('data-serie');
	});
});

describe('mapa por UF', () => {
	it('ano padrão é o mais recente, marcado como em andamento', async () => {
		const { status, html } = await abrir('mapa', '/mapa');
		expect(status).toBe(200);
		expect(html).toContain('Incidência por UF · 2026');
		expect(html).toContain('2026 ainda está em andamento');
		expect(html).toMatch(/<option value="2026" selected>/);
		expect(html).toContain('href="/serie-historica?uf=AC"');
	});

	it('?ano=2024 mostra 2024, sem aviso de andamento', async () => {
		const { html } = await abrir('mapa', '/mapa?ano=2024');
		expect(html).toContain('Incidência por UF · 2024');
		expect(html).not.toContain('ainda está em andamento');
		const json = JSON.parse(html.match(/<script type="application\/json" data-mapa>(.*?)<\/script>/)![1]);
		expect(json.valores.map((v: { uf: string }) => v.uf).sort()).toEqual(['AC', 'MG', 'RJ', 'SP']);
	});

	it('?ano=abc volta ao mais recente e avisa', async () => {
		const { status, html } = await abrir('mapa', '/mapa?ano=abc');
		expect(status).toBe(200);
		expect(html).toContain('Não há dados para “abc”');
		expect(html).toContain('Incidência por UF · 2026');
	});

	it('backend fora: 503', async () => {
		await estadoMock({ falhar: true });
		expect((await abrir('mapa', '/mapa')).status).toBe(503);
	});
});

describe('qualidade dos dados', () => {
	// fixtures: 2026 em andamento com muita notificação sem classificação; AC com UF de residência
	// ausente (crítico); RJ com data dos sintomas substituída (grave)
	it('ano padrão é o mais recente, em andamento, com indicadores, faixas por ano e UFs', async () => {
		const { status, html } = await abrir('qualidade-dos-dados', '/qualidade-dos-dados');
		expect(status).toBe(200);
		expect(html).toMatch(/<option value="2026" selected>/);
		expect(html).toContain('2026 ainda está em andamento');
		expect(html).toContain('Notificações em 2026');
		expect(html).toContain('Indicadores de 2026 — Brasil');
		expect(html).toContain('Classificação final — 2026');
		expect(html).toContain('Faixas por ano — Brasil');
		// 5 indicadores × 9 anos (2018–2026), com o ano exibido marcado e link para cada ano
		expect(html.match(/class="ds-alert-strip__cell"/g)).toHaveLength(45);
		expect(html.match(/aria-current="true"/g)).toHaveLength(6); // 5 do ano exibido + o país no seletor
		expect(html).toContain('href="?ano=2024"');
		expect(html).toContain('Por UF — 2026');
		expect(html).toContain('Como ler as faixas');
	});

	it('?ano=2024: sem aviso de andamento; UFs da pior para a melhor', async () => {
		const { html } = await abrir('qualidade-dos-dados', '/qualidade-dos-dados?ano=2024');
		expect(html).not.toContain('ainda está em andamento');
		const tabelaUf = html.slice(html.indexOf('id="por-uf"'), html.indexOf('id="por-ano"'));
		const ordem = ['Acre', 'Rio de Janeiro', 'Minas Gerais'].map((uf) => tabelaUf.indexOf(`>${uf}<`));
		expect(ordem.every((i) => i > 0)).toBe(true);
		expect(ordem).toEqual([...ordem].sort((a, b) => a - b));
		expect(tabelaUf).toContain('data-level="red"');
		expect(tabelaUf).toContain('Estimativa');
	});

	it('?ano=abc volta ao mais recente e avisa', async () => {
		const { status, html } = await abrir('qualidade-dos-dados', '/qualidade-dos-dados?ano=abc');
		expect(status).toBe(200);
		expect(html).toContain('Não há dados para “abc”');
		expect(html).toContain('Indicadores de 2026 — Brasil');
	});

	it('backend fora: 503', async () => {
		await estadoMock({ falhar: true });
		const { status, html } = await abrir('qualidade-dos-dados', '/qualidade-dos-dados');
		expect(status).toBe(503);
		expect(html).toContain('Dados temporariamente indisponíveis');
	});
});

describe('sobre, health check e 404', () => {
	it('sobre mostra a data da última geração dos dados', async () => {
		const { status, html } = await abrir('sobre', '/sobre');
		expect(status).toBe(200);
		expect(html).toMatch(/Os dados exibidos foram gerados em <strong><time datetime="[^"]+">17\/11\/2026<\/time>/);
		expect(html).toContain('Caso provável');
		expect(html).not.toMatch(/data-grafico|data-serie|data-mapa/);
	});

	it('sobre continua (200) sem o backend, sem a data', async () => {
		await estadoMock({ falhar: true });
		const { status, html } = await abrir('sobre', '/sobre');
		expect(status).toBe(200);
		expect(html).toContain('temporariamente indisponível');
	});

	it('/healthz responde 200 com o backend fora', async () => {
		await estadoMock({ falhar: true });
		const { GET } = await import('../src/pages/healthz');
		const resposta = await GET({} as never);
		expect(resposta.status).toBe(200);
		expect(resposta.headers.get('cache-control')).toBe('no-store');
	});

	it('404 com link para o início', async () => {
		const { status, html } = await abrir('404', '/nao-existe');
		expect(status).toBe(404);
		expect(html).toContain('Página não encontrada');
		expect(html).toContain('href="/"');
	});
});


describe('previsão', () => {
	it('padrão: melhor modelo, Brasil, 1 semana; gráfico, métricas, comparação e erro por horizonte', async () => {
		const { status, html } = await abrir('previsao', '/previsao');
		expect(status).toBe(200);
		expect(html).toContain('<h2 class="ds-figure__title"');
		expect(html).toContain('Ensemble — Brasil'); // menor NRMSE nas fixtures
		expect(html).toMatch(/aria-current="true"[^>]*>[\s\S]*?Ensemble/);
		for (const rotulo of ['NRMSE', 'MAE', 'RMSE', 'Cobertura do intervalo', 'Comparação entre os modelos', 'Erro por horizonte'])
			expect(html).toContain(rotulo);
		expect(html).toContain('Previsões são estimativas');
		expect(html).toContain('Previsão retroativa'); // as 4 semanas ficam antes do dado mais recente
		expect(html).toContain('Como a previsão é feita');
		const json = JSON.parse(html.match(/<script type="application\/json" data-previsao>(.*?)<\/script>/)![1]);
		expect(json.serie.futuro.map((f: { horizonte: number }) => f.horizonte)).toEqual([1, 2, 3, 4]);
		expect(json.serie.teste).toHaveLength(52);
		expect(json.horizonte).toBe(1);
	});

	it('?modelo=lstm&uf=MG&h=3 é respeitado e preservado nos links', async () => {
		const { html } = await abrir('previsao', '/previsao?modelo=lstm&uf=MG&h=3');
		expect(html).toContain('LSTM — Minas Gerais');
		expect(html).toMatch(/<option value="MG" selected>/);
		expect(html).toMatch(/<option value="3" selected>/);
		expect(html).toContain('href="/previsao?modelo=catboost&amp;uf=MG&amp;h=3"');
		expect(html).toContain('/previsao/modelos/lstm');
		const json = JSON.parse(html.match(/<script type="application\/json" data-previsao>(.*?)<\/script>/)![1]);
		expect(json.horizonte).toBe(3);
	});

	it('valores inválidos voltam ao padrão com aviso', async () => {
		const h = await abrir('previsao', '/previsao?h=9');
		expect(h.status).toBe(200);
		expect(h.html).toContain('O horizonte “9” não existe');
		const uf = await abrir('previsao', '/previsao?uf=XX');
		expect(uf.html).toContain('A UF “XX” não existe');
		const modelo = await abrir('previsao', '/previsao?modelo=xyz');
		expect(modelo.html).toContain('O modelo “xyz” não está disponível neste horizonte');
		expect(modelo.html).toContain('Ensemble — Brasil');
	});

	it('sem previsões exportadas: 200, estado vazio e ícones desabilitados', async () => {
		await estadoMock({ vazio: true });
		const { status, html } = await abrir('previsao', '/previsao');
		expect(status).toBe(200);
		expect(html).toContain('primeira execução da DAG de exportação');
		expect((html.match(/aria-disabled="true"/g) ?? []).length).toBeGreaterThanOrEqual(6);
		expect(html).not.toContain('data-grafico="previsao"');
	});

	it('backend fora: 503', async () => {
		await estadoMock({ falhar: true });
		const { status, html } = await abrir('previsao', '/previsao');
		expect(status).toBe(503);
		expect(html).toContain('Dados temporariamente indisponíveis');
	});

	it('página inicial: cartão da Previsão com link e o melhor modelo', async () => {
		const { html } = await abrir('index', '/');
		expect(html).toContain('data-secao="previsao" data-status="disponivel"');
		expect(html).toContain('Modelo de menor erro');
		expect(html).toContain('Ensemble');
		expect(html).toContain('href="/previsao"');
	});

	it('página inicial sem exportação: o cartão fica sem número, sem erro', async () => {
		await estadoMock({ vazio: true });
		const { status, html } = await abrir('index', '/');
		expect(status).toBe(200);
		expect(html).toContain('data-secao="previsao"');
		expect(html).not.toContain('Modelo de menor erro');
	});
});

describe('repasse das figuras', () => {
	it('repassa o PNG do backend e rejeita nomes e modelos fora do padrão', async () => {
		const { GET } = await import('../src/pages/previsao/imagens/[modelo]/[arquivo]');
		const chamar = (modelo: string, arquivo: string, h = '1') =>
			GET({ params: { modelo, arquivo }, url: new URL(`http://atlas.test/x?h=${h}`) } as never);
		const ok = await chamar('lstm', 'learning_curve.png');
		expect(ok.status).toBe(200);
		expect(ok.headers.get('content-type')).toBe('image/png');
		expect(ok.headers.get('cache-control')).toContain('max-age=86400');
		expect((await ok.arrayBuffer()).byteLength).toBeGreaterThan(10);
		expect((await chamar('lstm', 'nao_existe.png')).status).toBe(404);
		expect((await chamar('desconhecido', 'a.png')).status).toBe(404);
		expect((await chamar('lstm', '..%2Fsegredo.png')).status).toBe(404);
		expect((await chamar('lstm', 'a.txt')).status).toBe(404);
	});

	it('backend fora: 503, sem cache', async () => {
		await estadoMock({ falhar: true });
		const { GET } = await import('../src/pages/previsao/imagens/[modelo]/[arquivo]');
		const r = await GET({ params: { modelo: 'lstm', arquivo: 'learning_curve.png' }, url: new URL('http://atlas.test/x') } as never);
		expect(r.status).toBe(503);
		expect(r.headers.get('cache-control')).toBe('no-store');
	});
});

describe('documentação dos modelos', () => {
	async function abrirModelo(modelo: string, consulta = '') {
		const r = await container.renderToResponse(paginas.modelo, {
			params: { modelo },
			request: new Request(`http://atlas.test/previsao/modelos/${modelo}${consulta}`),
		});
		return { status: r.status, html: await r.text() };
	}

	it.each(['ensemble', 'catboost', 'lstm', 'svr', 'baseline_bayes', 'chronos'])('%s: texto, métricas e figuras', async (modelo) => {
		const { status, html } = await abrirModelo(modelo, '?h=2');
		expect(status).toBe(200);
		expect(html).toContain('Como funciona');
		expect(html).toContain('Erro por horizonte');
		expect(html).toContain('Erro por UF');
		expect(html).toContain(`/previsao/imagens/${modelo}/`);
		expect(html).toMatch(/<img[^>]+alt="[^"]+"/);
		expect(html).toContain(`href="/previsao?modelo=${modelo}&amp;h=2"`);
	});

	it('modelo ausente: 404', async () => {
		expect((await abrirModelo('xyz')).status).toBe(404);
	});

	it('backend fora: texto continua, com aviso', async () => {
		await estadoMock({ falhar: true });
		const { status, html } = await abrirModelo('lstm');
		expect(status).toBe(200);
		expect(html).toContain('Como funciona');
		expect(html).toContain('Dados temporariamente indisponíveis');
	});

	it('sem exportação: estados vazios, sem quebrar', async () => {
		await estadoMock({ vazio: true });
		const { status, html } = await abrirModelo('lstm');
		expect(status).toBe(200);
		expect(html).toContain('ainda não foi exportado');
		expect(html).toContain('ainda não tem figuras');
	});
});

/** JSON embutido num <script data-…> da página. */
function jsonDe(html: string, atributo: string) {
	return JSON.parse(html.match(new RegExp(`<script[^>]*${atributo}[^>]*>([\\s\\S]*?)</script>`))![1]);
}

describe('sazonalidade', () => {
	it('Brasil: ano padrão = último com dados, regiões pelo pico, cristas de 2018 a 2026', async () => {
		const { status, html } = await abrir('sazonalidade', '/sazonalidade');
		expect(status).toBe(200);
		expect(html).toContain('Incidência por semana e UF — 2026');
		expect(html).toContain('aria-label="País"');
		expect(html).toContain('casos prováveis'); // aviso de definição de caso do Brasil
		const mapa = jsonDe(html, 'data-heatmap');
		expect(mapa.regioes).toHaveLength(4);
		expect(mapa.semanas.at(-1)).toBe(20);
		const cristas = jsonDe(html, 'data-cristas');
		expect(cristas.destaque).toBe(2026);
		expect(cristas.temporadas.map((t: { ano: number }) => t.ano)).toEqual([2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]);
	});

	it('ano e ordem pela URL; cristas de uma região', async () => {
		const { html } = await abrir('sazonalidade', '/sazonalidade?ano=2024&ordem=nome&uf=MG');
		expect(html).toContain('— 2024');
		expect(jsonDe(html, 'data-heatmap').regioes).toEqual(['Acre', 'Minas Gerais', 'Rio de Janeiro', 'São Paulo']);
		expect(html).toContain('Temporadas — Minas Gerais');
		expect(html).toMatch(/<option value="MG" selected/);
	});

	it('Argentina: províncias, casos confirmados e a fonte do país', async () => {
		const { status, html } = await abrir('sazonalidade', '/sazonalidade?pais=ar&ano=2024');
		expect(status).toBe(200);
		expect(html).toContain('Incidência por semana e província — 2024');
		expect(html).toContain('casos confirmados');
		expect(html).toContain('Ministerio de Salud');
		expect(jsonDe(html, 'data-heatmap').regioes).toHaveLength(4);
		expect(html).toMatch(/<input type="hidden" name="pais" value="ar"/);
	});

	it('backend fora: 503 com o aviso', async () => {
		await estadoMock({ falhar: true });
		const { status } = await abrir('sazonalidade', '/sazonalidade');
		expect(status).toBe(503);
	});
});

describe('canal endêmico', () => {
	it('Brasil: período de referência dito, zona da semana em texto, UF em epidemia primeiro no painel', async () => {
		const { status, html } = await abrir('canal-endemico', '/canal-endemico');
		expect(status).toBe(200);
		expect(html).toContain('Canal endêmico — Brasil, 2026');
		expect(html).toContain('2018–2025 (8 anos de referência)');
		expect(html).toMatch(/Na SE 20\/2026, Brasil está <strong[^>]*>/);
		expect(html).toContain('não é um alerta oficial');
		// RJ tem os anos de referência baixos: em 2026 fica acima do esperado e abre o painel
		const painel = html.slice(html.indexOf('id="painel-regioes"'));
		expect(painel.indexOf('Rio de Janeiro')).toBeLessThan(painel.indexOf('São Paulo'));
		expect(painel).toMatch(/href="\/canal-endemico\?uf=RJ&amp;ano=2026"/);
		expect(painel).toMatch(/data-level="red"/);
	});

	it('região por link: canal de Minas Gerais com a tabela das semanas', async () => {
		const { html } = await abrir('canal-endemico', '/canal-endemico?uf=MG');
		expect(html).toContain('Canal endêmico — Minas Gerais, 2026');
		expect((html.match(/<th scope="row"[^>]*>SE \d+/g) ?? []).length).toBeGreaterThanOrEqual(20);
	});

	it('Argentina: 4 anos de referência com casos = histórico curto e referência insuficiente no painel', async () => {
		const { status, html } = await abrir('canal-endemico', '/canal-endemico?pais=ar&uf=N');
		expect(status).toBe(200);
		expect(html).toContain('Canal endêmico — Misiones, 2026');
		expect(html).toContain('Histórico curto: só 4 anos de referência com casos');
		expect(html).toContain('Referência insuficiente');
		expect(html).toMatch(/href="\/canal-endemico\?pais=ar&amp;uf=X&amp;ano=2026"/);
	});
});

describe('gravidade e perfil', () => {
	it('Brasil: cinco etapas com proporção, letalidade por UF e pirâmide por sexo', async () => {
		const { status, html } = await abrir('gravidade', '/gravidade?ano=2024');
		expect(status).toBe(200);
		const funil = jsonDe(html, 'data-funil').etapas.map((e: [string]) => e[0]);
		expect(funil).toEqual(['Notificados', 'Casos prováveis', 'Com sinais de alarme', 'Dengue grave', 'Óbitos']);
		expect(html).toContain('Letalidade por UF — 2024');
		expect(html).toMatch(/href="\/gravidade\?uf=SP&amp;ano=2024"/);
		const piramide = jsonDe(html, 'data-piramide');
		expect(piramide.comSexo).toBe(true);
		expect(piramide.faixas.map((f: [string]) => f[0])).toContain('20-49');
		expect(html).not.toContain('não publica sinais de alarme');
	});

	it('base pequena marcada na letalidade', async () => {
		// AC tem poucos casos prováveis em 2021 nas fixtures
		const { html } = await abrir('gravidade', '/gravidade?ano=2021');
		expect(html).toContain('(base pequena)');
	});

	it('Argentina: só confirmados, avisos do que a fonte não publica, pirâmide sem sexo', async () => {
		const { status, html } = await abrir('gravidade', '/gravidade?pais=ar&ano=2024');
		expect(status).toBe(200);
		expect(jsonDe(html, 'data-funil').etapas.map((e: [string]) => e[0])).toEqual(['Casos confirmados']);
		expect(html).toContain('não publica sinais de alarme, casos graves nem óbitos');
		expect(html).not.toContain('Letalidade por');
		expect(html).toContain('A fonte deste país não publica o sexo');
		expect(jsonDe(html, 'data-piramide').faixas[0][0]).toBe('Menores de 1 año');
	});
});

describe('evolução', () => {
	it('semana da URL no mapa, formulários GET que mantêm ano e semana', async () => {
		const { status, html } = await abrir('evolucao', '/evolucao?ano=2025&semana=12');
		expect(status).toBe(200);
		expect(html).toContain('Incidência por semana — Brasil, 2025');
		expect(html).toMatch(/<input type="range" name="semana"[^>]*value="12"/);
		expect(html).toContain('SE 12/2025');
		expect(html).toMatch(/<input type="hidden" name="ano" value="2025"/);
		expect(html).toMatch(/<input type="hidden" name="semana" value="12"/);
		expect(jsonDe(html, 'data-mapa-tempo').geo.nome).toBe('brasil-uf');
	});

	it('ranking de 2024 na corrida, da maior para a menor incidência', async () => {
		const { html } = await abrir('evolucao', '/evolucao?ano=2024');
		const corrida = jsonDe(html, 'data-corrida');
		expect(corrida.atual).toBe(2024);
		const incid = corrida.porAno['2024'].map((r: [string, number]) => r[1]);
		expect(incid).toEqual([...incid].sort((a: number, b: number) => b - a));
		expect(html).toContain('1º');
	});

	it('Argentina: províncias e a geometria pela API', async () => {
		const { status, html } = await abrir('evolucao', '/evolucao?pais=ar');
		expect(status).toBe(200);
		expect(jsonDe(html, 'data-mapa-tempo').geo).toEqual({ url: '/geo/ar.json', nome: 'regioes-ar' });
		expect(html).toContain('Misiones');
		expect(html).toMatch(/<input type="hidden" name="pais" value="ar"/);
	});
});

describe('seletor de país nas páginas principais', () => {
	it('série histórica, mapa, previsão e qualidade mostram o seletor, com os países sem dados em breve', async () => {
		for (const [pagina, caminho] of [
			['serie-historica', '/serie-historica'],
			['mapa', '/mapa'],
			['previsao', '/previsao'],
			['qualidade-dos-dados', '/qualidade-dos-dados'],
		]) {
			const { status, html } = await abrir(pagina, caminho);
			expect(status, caminho).toBe(200);
			expect(html, caminho).toContain('aria-label="País"');
			expect(html, caminho).toMatch(new RegExp(`<a[^>]*href="${caminho}"[^>]*aria-current="true"`));
			expect(html, caminho).toContain(`href="${caminho}?pais=ar"`);
			expect((html.match(/aria-disabled="true" title="[^"]*: em breve"/g) ?? []).length, caminho).toBe(10);
		}
	});

	it('série histórica da Argentina: províncias, casos confirmados, total e fonte do país', async () => {
		const { status, html } = await abrir('serie-historica', '/serie-historica?pais=ar');
		expect(status).toBe(200);
		expect(html).toContain('Casos confirmados por semana — Argentina');
		expect(html).toMatch(/<option value="" selected>\s*Argentina/);
		expect(html).toMatch(/<option value="N"[^>]*>Misiones<\/option>/);
		expect(html).toContain('Ministerio de Salud de la Nación');
		expect(html).not.toContain('SINAN/Ministério');
		expect(html).toMatch(/<input type="hidden" name="pais" value="ar"/);
		const misiones = await abrir('serie-historica', '/serie-historica?pais=ar&uf=N');
		expect(misiones.html).toContain('Casos confirmados por semana — Misiones');
		const invalida = await abrir('serie-historica', '/serie-historica?pais=ar&uf=SP');
		expect(invalida.html).toContain('A província “SP” não existe');
	});

	it('mapa da Argentina: geometria da API, províncias no ranking e links mantendo o país', async () => {
		const { status, html } = await abrir('mapa', '/mapa?pais=ar&ano=2024');
		expect(status).toBe(200);
		expect(html).toContain('Incidência por província · 2024');
		const mapa = jsonDe(html, 'data-mapa');
		expect(mapa.geo).toEqual({ url: '/geo/ar.json', nome: 'regioes-ar' });
		expect(mapa.valores.map((v: { uf: string }) => v.uf).sort()).toEqual(['B', 'C', 'N', 'X']);
		expect(mapa.linkUf).toBe('/serie-historica?pais=ar&uf=');
		expect(html).toContain('href="/serie-historica?uf=N&amp;pais=ar"');
		expect(html).toContain('Ranking das províncias');
	});

	it('mapa do Brasil continua com a geometria do site e os links antigos', async () => {
		const { html } = await abrir('mapa', '/mapa');
		const mapa = jsonDe(html, 'data-mapa');
		expect(mapa.geo.nome).toBe('brasil-uf');
		expect(mapa.linkUf).toBe('/serie-historica?uf=');
		expect(html).toContain('href="/serie-historica?uf=SP"');
	});

	it('previsão e qualidade da Argentina: aviso de indisponível, sem números do Brasil', async () => {
		const previsao = await abrir('previsao', '/previsao?pais=ar');
		expect(previsao.status).toBe(200);
		expect(previsao.html).toContain('Previsão ainda não disponível para Argentina');
		expect(previsao.html).not.toContain('data-previsao');
		const qualidade = await abrir('qualidade-dos-dados', '/qualidade-dos-dados?pais=ar');
		expect(qualidade.status).toBe(200);
		expect(qualidade.html).toContain('Qualidade dos dados ainda não disponível para Argentina');
		expect(qualidade.html).not.toContain('Classificação final — ');
	});

	it('geometria repassada pelo site: Argentina 200, outros países 404', async () => {
		const { GET } = await import('../src/pages/geo/[pais].json');
		const pedir = (pais: string) => GET({ params: { pais } } as never) as Promise<Response>;
		const ar = await pedir('ar');
		expect(ar.status).toBe(200);
		expect(ar.headers.get('content-type')).toBe('application/geo+json');
		expect((await ar.json()).features.map((f: { properties: { name: string } }) => f.properties.name).sort()).toEqual(['B', 'C', 'N', 'X']);
		expect((await pedir('br')).status).toBe(404);
		expect((await pedir('py')).status).toBe(404);
		await estadoMock({ falhar: true });
		expect((await pedir('ar')).status).toBe(503);
	});
});
