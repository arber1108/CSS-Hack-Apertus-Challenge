import { fold, queryWords, searchChats } from './chat-search';
import { SavedChat } from './chat-store';

function chat(id: string, title: string, answer: string, updatedAt = 1): SavedChat {
  return {
    id,
    title,
    lang: 'de',
    createdAt: updatedAt,
    updatedAt,
    messages: [
      { id: 1, from: 'user', text: title },
      { id: 2, from: 'bot', text: answer },
    ],
  };
}

const CHATS = [
  chat('rechnung', 'Wie viel muss ich selber zahlen?', "Ihre Franchise von CHF 2'500 ist noch nicht erreicht.", 3),
  chat('unterschied', 'Was ist der Unterschied zwischen Franchise und Selbstbehalt?', 'Die Franchise zahlen Sie zuerst.', 2),
  chat('praemie', 'Wie hoch ist die Prämie?', 'Die Prämie hängt vom Wohnort ab.', 1),
];

const ids = (q: string) => searchChats(CHATS, q).map((h) => h.chat.id);
const text = (q: string, i = 0) => searchChats(CHATS, q)[i].snippet.map((p) => (p.hit ? `[${p.text}]` : p.text)).join('');

describe('searchChats (CSS-66)', () => {
  it('finds a word in the title or in any message, title hits first', () => {
    expect(ids('franchise')).toEqual(['unterschied', 'rechnung']);
    expect(ids('wohnort')).toEqual(['praemie']);
  });

  it('ignores case and accents, and matches the beginning or a part of a word', () => {
    expect(ids('PRAMIE')).toEqual(['praemie']);
    expect(ids('franch')).toEqual(['unterschied', 'rechnung']);
    expect(ids('behalt')).toEqual(['unterschied']);
  });

  it('needs every word of the query (AND), in any order and in different messages', () => {
    expect(ids('zahlen franchise')).toEqual(['rechnung', 'unterschied']);
    expect(ids('franchise wohnort')).toEqual([]);
  });

  it('finds an amount with or without the thousands mark', () => {
    expect(ids('2500')).toEqual(['rechnung']);
    expect(ids("2'500")).toEqual(['rechnung']);
  });

  it('ranks the newer chat first when the score is equal', () => {
    expect(ids('wie')).toEqual(['rechnung', 'praemie']);
  });

  it('returns nothing for an empty query or one made of punctuation', () => {
    expect(ids('   ')).toEqual([]);
    expect(ids('?!')).toEqual([]);
  });

  it('gives a snippet from the answer with the match marked, in the original spelling', () => {
    expect(text('pramie')).toBe('Die [Prämie] hängt vom Wohnort ab.');
    expect(text('franch', 1)).toBe("Ihre [Franch]ise von CHF 2'500 ist noch nicht erreicht.");
  });

  it('uses the first question as snippet only when nothing else matches', () => {
    expect(text('selber')).toBe('Wie viel muss ich [selber] zahlen?');
  });

  it('cuts a long text around the first match', () => {
    const long = chat('long', 'Titel', `${'Wort '.repeat(40)}Selbstbehalt ${'danach '.repeat(40)}`);
    const parts = searchChats([long], 'selbstbehalt')[0].snippet;
    expect(parts[0].text).toBe('… ');
    expect(parts.find((p) => p.hit)?.text).toBe('Selbstbehalt');
    expect(parts.at(-1)?.text).toBe('…');
    expect(parts.map((p) => p.text).join('').length).toBeLessThan(130);
  });
});

describe('fold and queryWords', () => {
  it('folds to lower case without accents and keeps the length', () => {
    expect(fold('Prämie Égal')).toBe('pramie egal');
    expect(fold('Prämie').length).toBe('Prämie'.length);
  });

  it('splits a query into words, each once, without punctuation at the edges', () => {
    expect(queryWords(' Franchise,  franchise «Prämie»? ')).toEqual(['franchise', 'pramie']);
  });
});
