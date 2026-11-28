"use client";

import { useState } from "react";
import { Bookmark, BookmarkCheck } from "lucide-react";
import Button from "@/components/ui/Button";
import { faSaved } from "@/lib/fa/saved";
import { savedBuildUrl } from "@/lib/build-query";
import { createSnapshot, savedBuildId } from "@/lib/saved-builds";
import { deleteSavedBuild, saveBuild, useSavedBuilds, useSavedBuildsAvailable } from "@/lib/use-saved-builds";
import type { BuildRequest, RecCard } from "@/lib/view-types";

/** «ذخیره» toggle of a recommendation card. Hidden on the server, during
 *  hydration and when the browser blocks storage (private mode). */
export default function SaveBuildButton({
  card,
  request,
  title,
  summary,
}: {
  card: RecCard;
  request: BuildRequest;
  title: string;
  summary: string;
}) {
  const available = useSavedBuildsAvailable();
  const saved = useSavedBuilds();
  const [announce, setAnnounce] = useState("");
  if (!available) return null;

  const id = savedBuildId(
    card.parts.map((p) => p.productId),
    request,
  );
  const isSaved = saved.some((b) => b.id === id);

  const toggle = (): void => {
    if (isSaved) {
      if (deleteSavedBuild(id)) setAnnounce(faSaved.announceRemoved);
      return;
    }
    // the card's own parts are part of the URL, so reopening a saved build
    // shows these parts again instead of re-running the recommender
    const url = savedBuildUrl(request, card.parts) ?? `${window.location.pathname}${window.location.search}`;
    if (saveBuild(createSnapshot({ card, request, title, summary, url }))) setAnnounce(faSaved.announceSaved);
  };

  return (
    <>
      <Button
        variant={isSaved ? "hollow" : "neutral"}
        pressed={isSaved}
        ariaLabel={faSaved.saveAria(title)}
        onClick={toggle}
      >
        <span className="flex items-center gap-1">
          {isSaved ? <BookmarkCheck size={16} aria-hidden="true" /> : <Bookmark size={16} aria-hidden="true" />}
          {faSaved.save}
        </span>
      </Button>
      <span role="status" aria-live="polite" className="sr-only">
        {announce}
      </span>
    </>
  );
}
