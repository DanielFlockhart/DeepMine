"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  type Artwork,
  type Stacks,
  type Stack,
  loadArtwork,
  hasGlint,
  iconFor,
} from "./equipment";
import { PlayerPreview } from "./PlayerPreview";

// Positions are the outer edges of the 18px slots on the 176 × 166 Java panel.
// Scenario IDs use the player's inventory indices, with 0–8 on the hotbar.
const equipment = ["head", "chest", "legs", "feet"];
const slots = [
  ...equipment.map((id, i) => ({ id, x: 7, y: 7 + i * 18 })),
  { id: "offhand", x: 76, y: 61 },
  ...Array.from({ length: 36 }, (_, i) => ({
    id: String((i + 9) % 36),
    x: 7 + (i % 9) * 18,
    y: i < 27 ? 83 + Math.floor(i / 9) * 18 : 141,
  })),
];

function slotName(id: string) {
  const index = equipment.indexOf(id);
  if (index !== -1) return ["Helmet", "Chestplate", "Leggings", "Boots"][index];
  if (id === "offhand") return "Offhand";
  const i = Number(id);
  return i < 9
    ? `Hotbar slot ${i + 1}`
    : `Inventory row ${Math.floor(i / 9)}, column ${(i % 9) + 1}`;
}

// Choose the nearest slot in the next row when crossing into equipment.
function adjacentSlot(x: number, y: number, key: string) {
  const vertical = key === "ArrowUp" || key === "ArrowDown";
  const direction = key === "ArrowUp" || key === "ArrowLeft" ? -1 : 1;
  const candidates = slots.filter((s) =>
    vertical
      ? (s.y - y) * direction > 0
      : s.y === y && (s.x - x) * direction > 0,
  );
  const distance = (s: (typeof slots)[number]) =>
    Math.abs(s.y - y) * 176 + Math.abs(s.x - x);
  return candidates.sort((a, b) => distance(a) - distance(b))[0];
}

const readable = (id: string) =>
  id.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());

const levels = " I II III IV V VI VII VIII IX X".split(" ");
const singleLevel = new Set([
  "aqua_affinity",
  "binding_curse",
  "channeling",
  "flame",
  "infinity",
  "mending",
  "multishot",
  "silk_touch",
  "vanishing_curse",
]);
function describeStack(art: Artwork | undefined, stack?: Stack) {
  const icon = iconFor(art, stack);
  const name = stack?.id ? (icon?.name ?? readable(stack.id)) : "Empty";
  const enchants = Object.entries(stack?.enchantments ?? {}).map(
    ([id, level]) =>
      level === 1 && singleLevel.has(id)
        ? readable(id)
        : readable(id) + " " + (levels[level] ?? level),
  );
  return { icon, name, details: [...(icon?.effects ?? []), ...enchants] };
}

// Most glyphs are five pixels wide. The font sprite uses an 8 × 8 grid per glyph.
const glyphWidths = new Map(
  ["", "!',.:;i|", "\u0060l", ' "()*I[]t{}', "<>fk", "", "@~"].flatMap(
    (chars, width) => Array.from(chars, (c) => [c, width] as const),
  ),
);
function PixelText({ text }: { text: string }) {
  return (
    <span className="mc-text" aria-hidden="true">
      {Array.from(text, (char, i) => {
        const code = char.charCodeAt(0);
        return (
          <span
            key={i}
            style={{
              width: (glyphWidths.get(char) ?? 5) + "em",
              maskPosition: `-${(code % 16) * 8}em -${Math.floor(code / 16) * 8}em`,
            }}
          />
        );
      })}
    </span>
  );
}

type InventoryProps = {
  stacks: Stacks;
  selected: string;
  select: (id: string) => void;
  change?: (stacks: Stacks) => void;
  children: React.ReactNode;
};

export function Inventory({
  stacks,
  selected,
  select,
  change,
  children,
}: InventoryProps) {
  const [art, setArt] = useState<Artwork>();
  const [failed, setFailed] = useState(false);
  const [hover, setHover] = useState<string>();
  const [target, setTarget] = useState<string>();
  const dragging = useRef<string | null>(null);
  const current = describeStack(art, stacks[selected]);

  useEffect(() => {
    if (!failed) loadArtwork().then(setArt, () => setFailed(true));
  }, [failed]);

  function swap(from: string, to: string) {
    if (!change || from === to || (!stacks[from] && !stacks[to])) return;
    const next = { ...stacks };
    if (stacks[to]) next[from] = stacks[to];
    else delete next[from];
    if (stacks[from]) next[to] = stacks[from];
    else delete next[to];
    change(next);
    select(to);
  }

  function endDrag() {
    dragging.current = null;
    setTarget(undefined);
  }

  return (
    <div className="loadout-layout">
      <div className="inventory-wrap">
        <div
          className="inventory"
          role="group"
          aria-label="Player inventory"
          aria-busy={!art && !failed}
          data-ready={!!art}
          onPointerLeave={() => setHover(undefined)}
          style={
            art &&
            ({
              backgroundImage: `url(${art.background})`,
              "--mc-font": `url(${art.font})`,
              "--mc-glint": `url(${art.held.glint})`,
            } as React.CSSProperties)
          }
          onKeyDown={(e) => {
            if (e.key === "Escape") setHover(undefined);
          }}
        >
          {!art && !failed && (
            <span className="mc-loading" role="status">
              Loading inventory…
            </span>
          )}
          {art && (
            <>
              <span className="mc-crafting">
                <PixelText text="Crafting" />
              </span>
              <img
                className="mc-book"
                alt=""
                src={art.book}
                draggable={false}
              />
              <PlayerPreview art={art} stacks={stacks} />
            </>
          )}
          {slots.map(({ id, x, y }) => {
            const stack = stacks[id];
            const { icon, name, details } = describeStack(art, stack);
            const image = stack?.id ? icon?.image : art?.empty[id];
            const count = stack?.count ?? 1;
            const glint = hasGlint(stack);
            const description = [
              slotName(id),
              name,
              count > 1 ? "× " + count : "",
              ...details,
            ];
            return (
              <button
                key={id}
                type="button"
                data-slot={id}
                tabIndex={id === selected ? 0 : -1}
                title={failed ? name : undefined}
                aria-label={description.filter(Boolean).join(", ")}
                aria-pressed={id === selected}
                className={target === id ? "drop-target" : undefined}
                style={{ left: x + "em", top: y + "em" }}
                onClick={() => select(id)}
                onPointerEnter={(e) => {
                  if (e.pointerType !== "touch" && !dragging.current)
                    setHover(id);
                }}
                onPointerLeave={() => setHover(undefined)}
                onFocus={(e) => {
                  if (e.currentTarget.matches(":focus-visible")) setHover(id);
                }}
                onBlur={() => setHover(undefined)}
                onKeyDown={(e) => {
                  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
                  if (/^[1-9]$/.test(e.key) && !e.repeat)
                    swap(String(Number(e.key) - 1), id);
                  if (e.key.startsWith("Arrow")) {
                    e.preventDefault();
                    const next = adjacentSlot(x, y, e.key);
                    if (next) {
                      select(next.id);
                      e.currentTarget.parentElement
                        ?.querySelector<HTMLButtonElement>(
                          `[data-slot="${next.id}"]`,
                        )
                        ?.focus();
                    }
                  }
                }}
                draggable={!!change && !!stack?.id}
                onDragStart={(e) => {
                  dragging.current = id;
                  setHover(undefined);
                  e.dataTransfer.effectAllowed = "move";
                  e.dataTransfer.setData("text/plain", id);
                }}
                onDragOver={(e) => {
                  if (!dragging.current) return;
                  e.preventDefault();
                  setTarget(id);
                }}
                onDragLeave={() => setTarget(undefined)}
                onDragEnd={endDrag}
                onDrop={(e) => {
                  e.preventDefault();
                  if (dragging.current) swap(dragging.current, id);
                  endDrag();
                }}
              >
                {image ? (
                  <span
                    className={glint ? "mc-icon enchanted" : "mc-icon"}
                    style={glint ? { maskImage: `url(${image})` } : undefined}
                  >
                    <img src={image} alt="" draggable={false} />
                  </span>
                ) : stack?.id && (art || failed) ? (
                  <span className="mc-missing">?</span>
                ) : null}
                {stack?.id && count > 1 && art && (
                  <span className="mc-count">
                    <PixelText text={String(count)} />
                  </span>
                )}
                {art && stack?.id && hover === id && (
                  <span
                    className="mc-tooltip"
                    role="tooltip"
                    aria-label={[name, ...details].join(", ")}
                    style={{
                      [y < 61 ? "top" : "bottom"]: "108%",
                      transform: `translateX(-${((x + 9) / 176) * 100}%)`,
                    }}
                  >
                    <span className={glint ? "mc-rare" : undefined}>
                      <PixelText text={name} />
                    </span>
                    {details.map((line, i) => (
                      <PixelText key={i} text={line} />
                    ))}
                  </span>
                )}
              </button>
            );
          })}
        </div>
        {failed && (
          <button onClick={() => setFailed(false)}>
            Retry loading inventory artwork
          </button>
        )}
      </div>
      <div className="slot-editor">
        <small title={"Scenario slot " + selected}>{slotName(selected)}</small>
        <h3>{stacks[selected]?.id ? current.name : "Empty slot"}</h3>
        {current.details.length > 0 && (
          <ul className="slot-details" aria-label="Effects and enchantments">
            {current.details.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        )}
        {children}
      </div>
    </div>
  );
}
