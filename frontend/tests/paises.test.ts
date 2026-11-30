import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

import { PAISES, PAIS_PADRAO, nomeDaRegiao, paisDaUrl, paisPorCodigo } from '../src/data/paises';
import { PROVINCIAS_AR } from '../src/data/provincias-ar';

const publico = fileURLToPath(new URL('../public', import.meta.url));

describe('registro de países', () => {
	it('os 12 países da América do Sul, cada um com bandeira SVG 4:3 com viewBox', () => {
		expect(PAISES.map((p) => p.codigo).sort()).toEqual(
			['ar', 'bo', 'br', 'cl', 'co', 'ec', 'gy', 'pe', 'py', 'sr', 'uy', 've'].sort(),
		);
		for (const p of PAISES) {
			const svg = readFileSync(`${publico}${p.bandeira}`, 'utf8');
			expect(svg, p.codigo).toMatch(/viewBox="0 0 640 480"/);
			expect(svg, p.codigo).not.toMatch(/<script|javascript:/i);
		}
		expect(readFileSync(`${publico}/flags/LICENSE`, 'utf8')).toMatch(/MIT/);
	});

	it('só Brasil e Argentina têm dados; disponível só quem tem dados, e o Brasil sempre', () => {
		expect(PAISES.filter((p) => p.dados).map((p) => p.codigo)).toEqual(['br', 'ar']);
		for (const p of PAISES.filter((x) => x.disponivel)) expect(p.dados, p.codigo).toBeDefined();
		expect(paisPorCodigo(PAIS_PADRAO)?.disponivel).toBe(true);
	});

	it('disponíveis antes dos indisponíveis', () => {
		const ordem = PAISES.map((p) => p.disponivel);
		expect(ordem).toEqual([...ordem].sort((a, b) => Number(b) - Number(a)));
	});

	it('24 províncias argentinas com códigos ISO de uma letra, únicos', () => {
		expect(PROVINCIAS_AR).toHaveLength(24);
		expect(new Set(PROVINCIAS_AR.map((p) => p.sigla)).size).toBe(24);
		for (const p of PROVINCIAS_AR) expect(p.sigla).toMatch(/^[A-Z]$/);
		expect(nomeDaRegiao(paisPorCodigo('ar')!, 'N')).toBe('Misiones');
	});

	it('país da URL: padrão Brasil; país indisponível ou desconhecido também cai no Brasil', () => {
		const de = (q: string) => paisDaUrl(new URL(`http://x/mapa${q}`)).codigo;
		expect(de('')).toBe('br');
		expect(de('?pais=pe')).toBe('br');
		expect(de('?pais=zz')).toBe('br');
		const ar = paisPorCodigo('ar')!;
		expect(de('?pais=ar')).toBe(ar.disponivel ? 'ar' : 'br');
	});
});
