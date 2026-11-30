import { experimental_AstroContainer as AstroContainer } from 'astro/container';
import { describe, expect, it, vi } from 'vitest';

// A Argentina fica disponível neste arquivo para testar os links entre dois países
// (no registro ela só vira disponível na integração em hml).
vi.mock('../src/data/paises', async (importOriginal) => {
	const orig = await importOriginal<typeof import('../src/data/paises')>();
	return { ...orig, PAISES: orig.PAISES.map((p) => (p.codigo === 'ar' ? { ...p, disponivel: true } : p)) };
});

const { default: CountrySwitcher } = await import('../src/components/CountrySwitcher.astro');
const container = await AstroContainer.create();

const render = (atual: 'br' | 'ar', url: string) =>
	container.renderToString(CountrySwitcher, { props: { atual, url: new URL(url) } });

describe('CountrySwitcher', () => {
	it('país atual com aria-current; links mantêm os parâmetros, menos a região', async () => {
		const html = await render('br', 'http://x/serie-historica?uf=SP&ano=2024');
		expect(html).toContain('aria-label="País"');
		expect(html).toMatch(/<a[^>]*href="\/serie-historica\?ano=2024"[^>]*aria-current="true"/);
		expect(html).toMatch(/<a[^>]*href="\/serie-historica\?ano=2024&amp;pais=ar"/);
		expect(html).not.toMatch(/aria-current="true"[^>]*>\s*<img[^>]*alt="Argentina"/);
	});

	it('Brasil sem ?pais= na URL; de volta ao Brasil o país sai da URL', async () => {
		const html = await render('ar', 'http://x/mapa?pais=ar&uf=N');
		expect(html).toMatch(/<a[^>]*href="\/mapa"[^>]*>\s*<img[^>]*alt="Brasil"/);
		expect(html).toMatch(/<a[^>]*href="\/mapa\?pais=ar"[^>]*aria-current="true"/);
	});

	it('indisponível sem href, com aria-disabled e "em breve"; bandeiras com o nome do país', async () => {
		const html = await render('br', 'http://x/previsao?modelo=svr&h=2');
		for (const nome of ['Peru', 'Bolívia', 'Venezuela', 'Suriname']) {
			expect(html).toMatch(new RegExp(`aria-disabled="true" title="${nome}: em breve"`));
			expect(html).toContain(`alt="${nome}"`);
		}
		expect(html).not.toMatch(/href="[^"]*pais=pe/);
		expect((html.match(/aria-disabled="true"/g) ?? []).length).toBe(10);
		expect((html.match(/<img /g) ?? []).length).toBe(12);
		expect((html.match(/: em breve<\/span>/g) ?? []).length).toBe(10);
		// modelo e horizonte da previsão mantidos
		expect(html).toContain('href="/previsao?modelo=svr&amp;h=2&amp;pais=ar"');
	});
});
