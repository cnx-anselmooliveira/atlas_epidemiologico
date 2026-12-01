// Reprodução de uma sequência de quadros (semanas do mapa, anos da corrida): avança um quadro por
// passo até o último e para; a pessoa pausa e retoma. Nunca começa sozinha. Sem DOM nem timers
// próprios: quem usa passa o agendador (setInterval no navegador, relógio falso nos testes).

export interface Agendador {
	iniciar: (fn: () => void, ms: number) => unknown;
	parar: (id: unknown) => void;
}

export interface Reproducao {
	readonly indice: number;
	readonly tocando: boolean;
	tocar: () => void;
	pausar: () => void;
	alternar: () => void;
	ir: (indice: number) => void;
}

export function criarReproducao(opcoes: {
	total: number;
	inicio?: number;
	intervaloMs?: number;
	aoMudar: (indice: number) => void;
	aoTocar?: (tocando: boolean) => void;
	agendador?: Agendador;
}): Reproducao {
	const { total, intervaloMs = 700, aoMudar, aoTocar = () => {} } = opcoes;
	const agendador: Agendador = opcoes.agendador ?? {
		iniciar: (fn, ms) => setInterval(fn, ms),
		parar: (id) => clearInterval(id as ReturnType<typeof setInterval>),
	};
	let indice = Math.min(Math.max(opcoes.inicio ?? 0, 0), Math.max(total - 1, 0));
	let id: unknown = null;

	const pausar = () => {
		if (id === null) return;
		agendador.parar(id);
		id = null;
		aoTocar(false);
	};
	const ir = (novo: number) => {
		indice = Math.min(Math.max(novo, 0), total - 1);
		aoMudar(indice);
	};
	const tocar = () => {
		if (id !== null || total < 2) return;
		// no último quadro, tocar recomeça do primeiro
		if (indice >= total - 1) ir(0);
		aoTocar(true);
		id = agendador.iniciar(() => {
			ir(indice + 1);
			if (indice >= total - 1) pausar();
		}, intervaloMs);
	};
	return {
		get indice() {
			return indice;
		},
		get tocando() {
			return id !== null;
		},
		tocar,
		pausar,
		alternar: () => (id === null ? tocar() : pausar()),
		ir,
	};
}

/** Movimento reduzido pedido pelo sistema (sem transição animada). */
export function movimentoReduzido(): boolean {
	return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
}
