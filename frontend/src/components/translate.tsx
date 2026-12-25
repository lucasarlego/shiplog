import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Languages } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import type { Artigo, Job, Post } from "@/lib/types";
import { OP_IDIOMA_VERSAO } from "./generation";
import { Button } from "./ui/button";
import { Dialog } from "./ui/dialog";

/** Traduz a versão aberta; o resultado entra como uma nova versão (spec 011). */
export function TranslateButton({ versao, disabled, onStarted }: { versao: Post | Artigo; disabled: boolean; onStarted: () => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const post = "texto" in versao;
  const atual = versao.traducao || versao.parametros.idioma;
  const traduzir = useMutation({
    mutationFn: (idioma: string): Promise<Job> => (post ? api.traduzirPost(versao.id, idioma) : api.traduzirArtigo(versao.id, idioma)),
    onSuccess: () => {
      setOpen(false);
      onStarted();
      qc.invalidateQueries({ queryKey: ["jobs", "ativos"] });
      qc.invalidateQueries({ queryKey: ["geracoes", versao.projeto_id] });
    },
    onError: (e: ApiError) => toast.error(e.message, { description: e.erro.acao_sugerida ?? undefined }),
  });
  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)} disabled={disabled}>
        <Languages /> Traduzir
      </Button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={`Traduzir v${versao.versao} para`}
        description={`A tradução entra como uma nova versão, e esta continua como está.${post ? "" : " Os blocos de código ficam idênticos."} Usa a cota do seu Claude.`}
      >
        <div className="flex flex-wrap gap-2">
          {OP_IDIOMA_VERSAO.filter((o) => o.value !== atual).map((o) => (
            <Button
              key={o.value}
              variant="soft"
              onClick={() => traduzir.mutate(o.value)}
              loading={traduzir.isPending && traduzir.variables === o.value}
              disabled={traduzir.isPending}
            >
              {o.label}
            </Button>
          ))}
        </div>
      </Dialog>
    </>
  );
}
