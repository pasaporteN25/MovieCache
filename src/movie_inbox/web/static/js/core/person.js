import { cachedImageSrc } from "./card.js";
import { escapeAttr, escapeHtml } from "./format.js";

export const PERSON_ROLES = { director: "Dirección", cast: "Reparto" };

export function personYears(person) {
  return [person.birth_year, person.death_year].filter(Boolean).join("–");
}

export function personPortrait(person, name = person.name || "Persona") {
  const initial = Array.from(name.trim())[0]?.toUpperCase() || "P";
  const photo = person.image_url
    ? `<img src="${escapeAttr(cachedImageSrc(person.image_url))}" data-poster-image alt="" loading="lazy" decoding="async">`
    : "";
  return `<span class="person-portrait" aria-hidden="true">${photo}<span class="person-portrait-initial">${escapeHtml(initial)}</span></span>`;
}
