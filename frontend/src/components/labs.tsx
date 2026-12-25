import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Download, RefreshCw, Search } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import type { Lab } from "@/lib/types";
import { Button } from "./ui/button";
import { Skeleton } from "./ui/misc";

const simples = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Puxa o lab da vitrine: serve para criar o projeto e para atualizar um que já existe (spec 010). */
export function usePuxarLab(aoPuxar?: (id: number) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (labId: string) => api.puxarLab(labId),
    onSuccess: (p) => {
      qc.setQueryData(["project", p.id], p);
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["labs"] });
      toast.success(p.criado ? `${p.nome} puxado` : `${p.nome} atualizado`, {
        description: p.criado ? "Escolha os parâmetros e gere o post ou o artigo." : "A próxima geração usa a versão nova do lab.",
      });
      aoPuxar?.(p.id);
    },
    onError: (e: ApiError) => toast.error(e.message, { description: e.erro.acao_sugerida ?? undefined }),
  });
}

function LabItem({ lab, puxando, bloqueado, puxar }: { lab: Lab; puxando: boolean; bloqueado: boolean; puxar: () => void }) {
  return (
    <li className="flex items-center gap-4 px-4 py-3">
      <div className="min-w-0 flex-1">
        <div className="truncate font-medium">{lab.nome}</div>
        <p className="line-clamp-2 text-sm text-fg-muted">{lab.resumo}</p>
        <p className="mt-0.5 text-xs text-fg-subtle">
          {lab.framework} · {lab.finalizado ? "Finalizado" : "Em desenvolvimento"}
        </p>
      </div>
      {lab.projeto_id ? (
        <Link
          to={`/projetos/${lab.projeto_id}`}
          aria-label={`Abrir projeto ${lab.nome}`}
          className="inline-flex shrink-0 items-center gap-1 text-sm font-medium text-primary underline-offset-2 hover:underline"
        >
          Abrir projeto <ArrowRight className="size-4" />
        </Link>
      ) : (
        <Button size="sm" variant="soft" loading={puxando} disabled={bloqueado} onClick={puxar} aria-label={`Puxar ${lab.nome}`}>
          <Download /> Puxar
        </Button>
      )}
    </li>
  );
}

/** Modo Lab do compositor: escolhe um lab da vitrine de agentes. */
export function LabPicker() {
  const navigate = useNavigate();
  const [busca, setBusca] = useState("");
  const labs = useQuery({ queryKey: ["labs"], queryFn: api.labs, retry: false, staleTime: 0 });
  const puxar = usePuxarLab((id) => navigate(`/projetos/${id}`));
  const palavras = simples(busca).split(/\s+/).filter(Boolean);
  const achados = (labs.data ?? []).filter((l) => {
    const texto = simples([l.nome, l.resumo, l.framework, ...l.tecnologias].join(" "));
    return palavras.every((p) => texto.includes(p));
  });

  if (labs.isLoading) return <Skeleton className="h-40 w-full" />;
  if (labs.isError) {
    const e = labs.error as ApiError;
    return (
      <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-surface p-4 text-left text-sm">
        <div className="min-w-0 flex-1">
          <p className="font-medium">{e.message}</p>
          {e.erro.acao_sugerida && <p className="text-fg-muted">{e.erro.acao_sugerida}</p>}
        </div>
        <Button size="sm" variant="soft" loading={labs.isFetching} onClick={() => labs.refetch()}>
          <RefreshCw /> Tentar de novo
        </Button>
      </div>
    );
  }
  return (
    <div className="w-full overflow-hidden rounded-xl border border-border bg-surface text-left shadow-md">
      <div className="flex items-center gap-2 border-b border-border px-4">
        <Search className="size-4 shrink-0 text-fg-subtle" />
        <input
          value={busca}
          onChange={(e) => setBusca(e.target.value)}
          aria-label="Buscar lab"
          placeholder="Buscar por nome, framework ou tecnologia"
          className="h-11 min-w-0 flex-1 bg-transparent outline-none placeholder:text-fg-subtle"
        />
      </div>
      {achados.length ? (
        <ul aria-label="Labs da vitrine" className="max-h-96 divide-y divide-border overflow-y-auto">
          {achados.map((lab) => (
            <LabItem
              key={lab.id}
              lab={lab}
              puxando={puxar.isPending && puxar.variables === lab.id}
              bloqueado={puxar.isPending}
              puxar={() => puxar.mutate(lab.id)}
            />
          ))}
        </ul>
      ) : (
        <p className="p-6 text-center text-sm text-fg-muted">
          {labs.data?.length ? "Nenhum lab combina com a busca." : "A vitrine ainda não tem labs com agent.toml."}
        </p>
      )}
    </div>
  );
}
