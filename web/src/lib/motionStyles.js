import recipes from '../../../rules/motion/recipes.json' with { type: 'json' };
import bundles from '../../../rules/motion/style-bundles.json' with { type: 'json' };
// Keep the old eight-section attachment distinct from NEW Styles' complete native adaptations.
export const catalog = recipes;
export const completeRecipes = bundles;
/* The film's look (Wan, 11 Nov 2026). "auto" is the default: the worker picks one of the 2D styles at random, never the
   same as the last few films (backend/semasa/motion_skins.py). The four older designs stay at the end, used only when chosen
   by hand: nothing picks them automatically. */
export const SKIN_IDS = ['comic', 'pixel', 'chalk', 'glow', 'flat', 'papercut', 'dankoe', 'riso', 'blueprint', 'transit', 'swiss', 'whiteboard'];
export const LEGACY_DESIGN_IDS = ['bright-editorial', 'continuous-line', 'blur-photo', 'blur-full'];
export const designOptions = [
  {id:'auto', name:'Random · one of the 2D styles (recommended)', bm:'Rawak · satu daripada gaya 2D (disyorkan)', group:'auto'},
  {id:'comic', name:'Kak Lin comic', bm:'Komik Kak Lin', group:'skin'},
  {id:'pixel', name:'Pixel art', bm:'Piksel', group:'skin'},
  {id:'chalk', name:'Chalkboard', bm:'Papan hitam', group:'skin'},
  {id:'glow', name:'Glow sketch', bm:'Lakaran bercahaya', group:'skin'},
  {id:'flat', name:'Flat vector', bm:'Vektor rata', group:'skin'},
  {id:'papercut', name:'Paper cut-out', bm:'Potongan kertas', group:'skin'},
  {id:'dankoe', name:'Minimal line', bm:'Garis minimal', group:'skin'},
  {id:'riso', name:'Risograph print', bm:'Cetakan risograf', group:'skin'},
  {id:'blueprint', name:'Blueprint', bm:'Pelan biru', group:'skin'},
  {id:'transit', name:'Transit map', bm:'Peta transit', group:'skin'},
  {id:'swiss', name:'Swiss graphic', bm:'Grafik Swiss', group:'skin'},
  {id:'whiteboard', name:'Whiteboard', bm:'Papan putih', group:'skin'},
  {id:'bright-editorial', name:'Design 1 · Original Bright Photo / Diagram / Editorial'},
  {id:'continuous-line', name:'Design 2 · Continuous Line (approved v17)'},
  {id:'blur-photo', name:'Design 3 · Blurred photo background with the sharp picture on top'},
  {id:'blur-full', name:'Design 4 · Fully blurred photo background (no sharp picture)'},
];
const bright = { ...recipes[3], id: 'bright-education', name: 'Bright education (Financial Education motifs)' };
const supported = new Set(['auto', 'bright-education', 'financial-education-reel',
  ...bundles.filter(r => r.kind === 'native-motion' && !r.required_assets.length).map(r => r.id)]);
// Idea/source inputs support native illustrations, NOT uploaded footage/captures/mattes.
export const recipeOf = (id) => [...catalog, ...bundles].find(r => r.id === id && supported.has(id)) || bright;
export function recipeOptions() {
  return [{ id: 'auto', name: 'Auto · suitable educational adaptation' }, bright, ...bundles, ...catalog].map(r => ({
    ...r, available: supported.has(r.id),
    reason: r.duplicate_of ? 'Source duplicates Tutorial / Screen Recording; no testimonial recipe supplied' :
      r.kind === 'uploaded-footage' ? 'Uploaded-footage editing unavailable; needs original video, real captures and timing' :
      supported.has(r.id) ? '' : 'Needs uploaded assets not yet supported by this form',
  }));
}
export const styleOf = (id) => supported.has(id) ? id : 'bright-education';
