#!/usr/bin/env python3
#
# Progamma per testare regex
#
# ruff: noqa: I001 - Import block is un-sorted or un-formatted
# ruff: noqa: C401 - Unnecessary generator (rewrite as a set comprehension) help: Rewrite as a set comprehension (Ruff C401)
# ruff: noqa: 113 - Use `enumerate()` for index variable `index` in `for` loop (Ruff SIM113)
# ruff: noqa: E402 - Module level import not at top of file
#

from __future__ import annotations

import sys; sys.dont_write_bytecode = True

import re

from typing import TypedDict

from pyLnLib.logger import get_logger
from pyLnLib.system import clean_doc
from pyLnLib.lndict import lnDict
from pyLnLib.colors import get_colors

logger = get_logger()
C = get_colors()




class RegexItemsDict(TypedDict, total=False):
    # - source_data sarà riempito solo per il primo item dell'occurrencies
    # - perché l'originale potrebbessere stato normalizzato
    source_data: str
    index: list[int] # contiene gli indici delle occurrencies. Se più di uno vuol dire che include altri context poi disabilitati
    ignore_case: bool

    matched_string: str
    matched_string_length: int

    matching_start: int # riferito a source_data
    matching_end: int # riferito a source_data

    context_string: str
    context_start: int
    context_end: int
    context_length: int # intesa come parte prima/dopo di start/end
    collapsed_matched_strings: list[str] # riempito durante il merge a contenere tutte quelle accorpate

    ignore_on_print: bool

# ---------------------------------------------------------------------------
# Factory: crea un lnDict destinato a contenere un RegexItemsDict.
# Nessun default: le chiavi mancanti danno KeyError in lettura.
# ---------------------------------------------------------------------------
def lnRegexItems(data: RegexItemsDict | dict | None = None) -> lnDict:
    """Crea un lnDict con schema RegexItemsDict.

    - Non aggiunge default: le chiavi mancanti sollevano KeyError in lettura
      (comportamento nativo di lnDict.__getitem__ per chiavi piatte).
    - Converte ricorsivamente eventuali dict/liste annidati in lnDict
      (via lnDict.__setitem__), utile se in futuro aggiungi campi strutturati.
    """
    return lnDict(data) if data else lnDict()

lnRegexItemsT = lnDict  # oppure usa direttamente lnDict nelle annotazioni

    # def to_dict(self) -> dict[str, object]:
    #     """Converte l'oggetto in un dizionario."""
    #     return asdict(self)



def _escape_terms(terms: list[str], boundary: bool) -> list[str]:
    """
    Escape a list of terms and optionally wrap them with word boundaries.
    """
    wrapper = r"\b{}\b" if boundary else "{}"

    return [ wrapper.format(re.escape(term)) for term in terms ]




# =============================================================
#  partiamo dall'assunto che sia già stato fatto il sort delle occurrencies
#   occurrencies è per comodità una list[lnDict]
# =============================================================
def mergeOccurrencies(occurrencies: list[lnRegexItemsT]) -> list[lnRegexItemsT]:
    """ provvede a fare un merge, sorted, dei context trovati
        se trova due contesti che si sopvarppongono, provvede
        ad allargare quello più idoneo
    """
    n_occurrencies = len(occurrencies)
    if n_occurrencies <= 1:
        return occurrencies


    # devo fare in modo di allargare sempre il contesto del next e rendere invalido il primo
    # ----------------------------------------------------
    # Se ci troviamo nelle condizioni che seguono allora
    # si allargheranno i context_start context_end di next per ospitare
    # gli spazi di curr e flagghiamo curr come ignore_on_print
    # curr        !-----------------!
    # next_1         !---------!            # (caso di una word interna ad un altra... "in" "tannino"))
    # next_2         !-----------------!
    # ----------------------------------------------------
    _range=list(range(0, n_occurrencies-1, 1))  # start=1, stop=max (escluso), step=1  [1,2,3,...,n]
    for index in _range:
        curr = occurrencies[index]
        next = occurrencies[index+1]
        curr_start, curr_end = curr.context_start, next.context_end
        next_start, next_end = next.context_start, next.context_end

        if curr_start <= next_start <= curr_end:
            """ next_start all'interno del current"""
            curr.ignore_on_print = True
            next_start = curr_start  # portiamo il next_start al current
            next_end = max(curr_end, next_end) # prendiamo il max_exd tra curr e next
            next.collapsed_matched_strings.extend(curr.collapsed_matched_strings)

    return occurrencies


# =============================================================
#  partiamo dall'assunto che sia già stato fatto il sort delle occurrencies
#   occurrencies è per comodità una list[lnDict]
# =============================================================
def mergeOccurrencies_B(occurrencies: list[lnRegexItemsT]) -> list[lnRegexItemsT]:
    """ provvede a fare un merge, sorted, dei context trovati
        se trova due contesti che si sopvarppongono, provvede
        ad allargare quello più idoneo
    """
    n_occurrencies = len(occurrencies)
    if n_occurrencies <= 1:
        return occurrencies

    # devo fare in modo di allargare sempre il contesto del next e rendere invalido il primo
    # ----------------------------------------------------
    # Se ci troviamo nelle condizioni che seguono allora
    # si allargheranno i context_start context_end di next per ospitare
    # gli spazi di curr e flagghiamo curr come ignore_on_print
    # curr !-----------------!
    # next      !---------!            # (caso di una word interna ad un altra... "in" "tannino"))
    # next      !-----------------!
    # ----------------------------------------------------
    _range=list(range(0, n_occurrencies-1, 1))  # start=1, stop=max (escluso), step=1  [1,2,3,...,n]
    for index in _range:
        curr = occurrencies[index]
        next = occurrencies[index+1]
        next.ignore_on_print = False
        curr.ignore_on_print = False
        if curr.context_start <= next.context_start <= curr.context_end: # se next rientra nel current context
            curr.ignore_on_print = True
            next.context_start = curr.context_start  # allarghiamo il next context_start
            next.context_end = max(curr.context_end, next.context_end) # allarghiamo il next context_end
            next.collapsed_matched_strings.extend(curr.collapsed_matched_strings)
            next.index.extend(curr.index)  # estendiamo l'indice di curr con quello di next
        elif (curr.context_start <= next.context_start) and (next.context_end <= curr.context_end): # se next rientra nel current context
            curr.ignore_on_print = True
            next.context_start = curr.context_start  # allarghiamo il next context_start
            next.context_end = curr.context_end # allarghiamo il next context_end
            next.collapsed_matched_strings.extend(curr.collapsed_matched_strings)
            next.index.extend(curr.index)  # estendiamo l'indice di curr con quello di next

    return occurrencies


def highligth_occurrencies(occurrencies: list[lnDict], words_list: list[str]):
    logger.info("found occurrencies: %s", len(occurrencies))
    if not occurrencies:
        logger.info("non trovate")
        return

    logger.info("words to find: \n%s", words_list)
    source_data = occurrencies[0].pop("source_data")

    for item in occurrencies:
        string=item.matched_string
        if 'ignore_on_print' in item and item.ignore_on_print:
            logger.info("occurrency: %s is included in the next item", string)
            continue
        logger.info("occurrency: %s ...processing", string)

        ctx_start = item.context_start
        ctx_end = item.context_end
        context = source_data[ctx_start:ctx_end]

        # Costruisci gli span delle stringhe da colorare, in coordinate relative al context
        spans: list[tuple[int, int]] = []

        # ordino gli item in modo da modificare prima le stringhe più grandi
        collapsed_matched_strings = sort_list_by_length(item.collapsed_matched_strings, reverse=True)

        for s in collapsed_matched_strings:
            if not s:
                continue
            # Trova TUTTE le occorrenze di s nel context, case-insensitive
            for m in re.finditer(re.escape(s), context, flags=re.IGNORECASE):
                spans.append((m.start(), m.end()))


        # Ordina e unisci gli span sovrapposti (evita colorazioni annidate sporche)
        spans.sort()
        merged_spans: list[tuple[int, int]] = []
        merged_spans.append(spans[0]) # carichiamo la prima occurrency
        for start, end in spans[1:]:
            prev_start, prev_end = merged_spans[-1]
            if start <= prev_end:
                merged_spans[-1] = (prev_start, max(prev_end, end))
            else:
                merged_spans.append((start, end))
            pos = end

        # Ricostruisci il context colorato
        out = []
        pos = 0
        for start, end in merged_spans:
            out.append(context[pos:start])
            out.append(f"{C.yellowH}{context[start:end]}{C.reset}")
            pos = end
        out.append(context[pos:])
        colored = "".join(out)

        logger.info("context[:%s]: matches[%s]: %s ...", item.context_length, len(occurrencies), colored)



def sort_list_by_length(items: list[str] | list[list], reverse: bool = False) -> list:
    return sorted(items, key=len, reverse=reverse)

def highligth_occurrencies_A(occurrencies: list, words_list: list):
    logger.info("found occurrencies: %s", len(occurrencies))
    if len(occurrencies) > 0:
        logger.info("words to find: \n%s", words_list)
        source_data=occurrencies[0]["source_data"] # si trova solo sulla prima occurrency
        context = None
        for item in occurrencies:
            string = item.matched_string
            if 'ignore_on_print' in item and item.ignore_on_print:
                logger.info("ignoring occurrency: %s", string)
                continue

            # ordino gli item in modo da modificare prima le stringhe più grandi
            collapsed_matched_strings = sort_list_by_length(item.collapsed_matched_strings, reverse=True)
            context = source_data[item.context_start:item.context_end]

            for string in collapsed_matched_strings:
                context = regex_replace(context, string, f"{C.yellowH}{string}{C.reset}", ignore_case=True)

            logger.info("context[:%s]: %s ...", item.context_length, context)

    else:
        logger.info("non trovate")
    logger.info("found occurrencies: %s", len(occurrencies))





# occhio che nel caso di and se non ci sono limiti di distanza tra le parole, allora il context_start e context_end
# saranno quelli della prima e ultima occurrency trovata, quindi non necessariamente quelli della occurrency
#################################
# Il tipo di ritorno è list[lnDict] (non list[RegexItemsDict]).
#   lnDict è un dict, quindi è compatibile a runtime con chi si aspetta un dict.
#   Ogni item è costruito con lnRegexItems({...}): la factory accetta un dict e lo converte in lnDict
#################################
def _processOccurrencies(p, source_data: str,
                        context_length: int=0,
                        ignore_case: bool=False) -> list[lnDict]:

    logger.debug(clean_doc(f"""processItems called with:
        compiled_pattern={p}
        context_length={context_length}
        ignore_case={ignore_case}"""))

    occurrencies: list[lnDict] = []

    matches = [ (m.start(), m.end(), m.group()) for m in p.finditer(source_data) ]
    index: int=0
    for start, end, matched_string in matches:
        occurrence = lnRegexItems({ # torna già lnDict
            "index": [index],
            "matched_string": matched_string,
            "matched_string_length": len(matched_string),
            "matching_start": start,
            "ignore_on_print": False,
            "matching_end": end,
            "ignore_case": ignore_case,
            "context_length": context_length,
            "context_start": max(0, start - context_length),
            "context_end": min(len(source_data), end + context_length),
            "collapsed_matched_strings": [matched_string],
        })

        occurrencies.append(occurrence)
        index += 1 # for index variable `index` in `for` loop (Ruff SIM113)

    return occurrencies

# ===================================================
#
# ===================================================
# @this_function_executing_time
def search_term( source_data: str, terms: list[str],
                *,
                boundary: bool = True,
                normalize_text: bool = False,
                ignore_case: bool = True,
                context_length: int = 0,
            ) -> list[lnRegexItemsT]:
    """
    Search a single word/string in the source text.

    :param source_data: Source text.
    :param term: Word or string to search.
    :param boundary: If True, match whole words only.
    :param normalize_text: Normalize whitespace and new_line before searching.
    :param ignore_case: Case-insensitive search.
    :param context_length: Number of surrounding characters to include.
    :return: List of RegexItems.
    """

    logger.function(clean_doc(f"""search_term called with:
        terms={terms}
        normalize_text={normalize_text}
        context_length={context_length}
        ignore_case={ignore_case}"""))

    if len(terms) != 1:
        logger.error("search_term() requires exactly one search term\nwords received: %s", terms, exit=True)

    pattern = _escape_terms(terms, boundary)[0]

    flags = re.UNICODE
    if ignore_case:
        flags |= re.IGNORECASE

    p = re.compile(pattern, flags)
    # occurrencies = re.findall(pattern, source_data, flags=flags)
    # logger.debug("found occurrencies: %s", len(occurrencies))


    return _processOccurrencies(p,
                                source_data=source_data,
                                ignore_case=ignore_case,
                                context_length=context_length,
                            )




# ===================================================
#
# ===================================================
# @this_function_executing_time
def regex_replace(input_string: str, substring: str, replace_string: str, ignore_case: bool=False) -> str:
    f_inline =False
    flags = re.UNICODE
    if ignore_case:
        flags |= re.IGNORECASE
        inline_flag = '(?i)'
    else:
        inline_flag = ''

    if f_inline:
        result = re.sub(inline_flag + re.escape(substring), replace_string, input_string)
    else:
        compiled_pattern = re.compile(re.escape(substring), flags)
        result = compiled_pattern.sub(replace_string, input_string)

    return result




# ===================================================
# Builds a regex pattern from a list of terms with optional boundary matching
# Search words in any order
# :param terms: List of terms to match
# :param boundary: Whether to match whole word boundaries
# :return: A regex pattern string
# ===================================================
def _build_lookahead_pattern(terms: list[str], boundary: bool) -> str:

    # logger = get_logger()
    logger.function(clean_doc(f"""build_lookahead_pattern called with:
        terms={terms}
        boundary={boundary}"""))


    escaped = _escape_terms(terms, boundary)
    return "".join( rf"(?=.*{term})" for term in escaped ) + ".*"


# ===================================================
# Builds a regex pattern from a list of terms with optional boundary matching
# Search words in sequential order
# :param terms: List of terms to match
# :param boundary: Whether to match whole word boundaries
# :return: A regex pattern string
# ===================================================
def _build_sequence_pattern(terms: list[str], boundary: bool) -> str:
    logger.function(clean_doc(f"""build_sequence_pattern called with:
        terms={terms}
        boundary={boundary}"""))

    escaped = _escape_terms(terms, boundary)
    return ".*".join(escaped)


# ===================================================
# Builds a regex pattern for near terms search
# ===================================================
def _build_near_words(terms: list[str],
                        max_words_between: int,
                        min_words_between: int=0,
                        boundary: bool = True,
                        any_order: bool = False,
                    ) -> str:
    """
    Builds a regex pattern to search two terms within a maximum number
    of words.

    :param terms: List containing exactly two words/strings.
    :param min_words_between: Minimum number of words between the terms.
    :param max_words_between: Maximum number of words between the terms.
    :param boundary: Match whole words if True, otherwise substrings.
    :param any_order: Search terms in both directions.
    :return: Regex pattern string.
    """

    logger.function(clean_doc(f"""build_near_pattern called with:
        terms={terms}
        min_words_between={min_words_between}
        max_words_between={max_words_between}
        any_order={any_order}
        boundary={boundary}"""))

    if len(terms) != 2:
        logger.error(f"NEAR search requires exactly two terms: got {terms}",exit=True, stacklevel=1)
        # raise ValueError("NEAR search requires exactly two terms")

    # wrapper = r"\b{}\b" if boundary else "{}"
    escaped = _escape_terms(terms, boundary)
    term1, term2 = escaped

    separator = rf"(?:\W+\w+){{{min_words_between},{max_words_between}}}\W+"

    forward = term1 + separator + term2

    if any_order:
        backward = term2 + separator + term1
        return rf"(?:{forward}|{backward})"

    return forward


# ===================================================
#
# ===================================================
def _build_multi_near_words( terms: list,
                            max_words_between: int,
                            min_words_between: int=0,
                            ):
    logger.function(clean_doc(f"""_build_multi_near_words:
                                terms={terms}
                                min_words_between={min_words_between}
                                max_words_between={max_words_between}
                            """))


    # Costruisci il pattern come nel tuo codice ma per N parole
    pattern_parts = [rf'\b{terms[0]}\b']
    for i in range(1, len(terms)):
        # Usa \W+ invece di \s+ per essere più flessibile con la punteggiatura
        pattern_parts.append(rf'\W+(?:\w+\W+){{{min_words_between},{max_words_between}}}{terms[i]}\b')

    pattern = ''.join(pattern_parts)

    return pattern





# ---------------------------------------------------------------------------------------------------------------------------
# Aspetto	                lambda x.get(...)	                            itemgetter
# Velocità	                più lenta (chiamata Python per ogni elemento)	più veloce (C-level, nessuna chiamata Python)
# Gestione chiave mancante	sicura (default=0)	                            solleva KeyError
# Leggibilità	            buona	                                        buona
# ---------------------------------------------------------------------------------------------------------------------------
def sort_occurrencies_lambda(occurrencies_list: list[lnRegexItemsT], source_data: str):
    if not occurrencies_list:
        return []
    sorted_occ = sorted( occurrencies_list, key=lambda x: x.get("matching_start", 0), )
    sorted_occ[0]["source_data"] = source_data
    return sorted_occ


def sort_occurrencies_itemgetter(occurrencies_list: list[lnRegexItemsT], source_data: str):
    if not occurrencies_list:
        return []

    # -facciamo il sort per matching_start
    from operator import itemgetter
    sorted_occurrencies = sorted(occurrencies_list, key=itemgetter("matching_start"), reverse=False) # più veloce

    # - inseriamo nella prima occurrency il source_data
    sorted_occurrencies[0]["source_data"] = source_data  # - il text sorgente lo trovo nella prima occurrency.

    return sorted_occurrencies

sort_occurrencies=sort_occurrencies_itemgetter







# ===================================================
#
# ===================================================
# @this_function_executing_time
def and_search(source_data: str,
                words_list: list,
                normalize_text: bool = True,
                min_words_between: int = 0,
                max_words_between: int = 0, # 0: indicates no limit on the number of words between the terms
                ignore_case: bool = True,
                any_order: bool = True,
                context_length: int = 0,
                boundary: bool=False) -> list[lnRegexItemsT]:
    """
    Cerca tutte le parole/string nel testo devono seistere.
    """
    # logger=get_logger()
    logger.function(clean_doc(f"""and_search called with:
        words_list={words_list}
        normalize_text={normalize_text}
        min_words_between={min_words_between}
        max_words_between={max_words_between}
        ignore_case={ignore_case}
        any_order={any_order}
        context_length={context_length}
        boundary={boundary}"""))


    # Validazione input
    if max_words_between < 0 or min_words_between < 0 or max_words_between<min_words_between:
        logger.error("Input non valido. Fornire valori validi per la distanza delle words. %s,%s", min_words_between, max_words_between)
        sys.exit(1)

    if normalize_text:
        source_data = source_data.replace(r'\n', ' ')
        source_data = ' '.join(source_data.split())

    if max_words_between > 0:
        if len(words_list) > 2:
            pattern = _build_multi_near_words(terms=words_list,
                                        min_words_between=min_words_between,
                                        max_words_between=max_words_between)
        else:
            pattern = _build_near_words(terms=words_list,
                                        min_words_between=min_words_between,
                                        max_words_between=max_words_between,
                                        any_order=any_order,
                                        boundary=boundary)
    elif any_order:
        pattern = _build_lookahead_pattern(terms=words_list, boundary=boundary)
    else:
        pattern = _build_sequence_pattern(terms=words_list, boundary=boundary)


    flags = re.UNICODE | re.IGNORECASE if ignore_case else re.UNICODE
    p = re.compile(pattern, flags=flags)
    occurrencies_list = _processOccurrencies(p,
                                            source_data=source_data,
                                            context_length=context_length,
                                            ignore_case=ignore_case,
                                        )


    return sort_occurrencies(occurrencies_list, source_data)


# =============================================================
# viene effettuatlo il search per ogni word
# i risultati vengono ordinati in funzione della posizione nel testo
# =============================================================
def or_search(source_data: str,
                words_list: list,
                normalize_text: bool = True,
                ignore_case: bool = True,
                context_length: int = 200,
                boundary: bool=False,
                force_log: bool = False) -> list[lnRegexItemsT]:
    """
    Cerca tutte le parole/string nel testo devono seistere.
    """
    # logger = get_logger()
    logger.trace(clean_doc(f"""or_search called with:
        words_list={words_list}
        normalize_text={normalize_text}
        ignore_case={ignore_case}
        context_length={context_length}
        boundary={boundary}
        """), force_log=force_log)


    # facciamolo solo una volta
    if normalize_text:
        source_data = source_data.replace(r'\n', ' ')
        source_data = ' '.join(source_data.split())


    flags = re.UNICODE | re.IGNORECASE if ignore_case else re.UNICODE

    occurrencies_list = []
    for term in words_list:
        logger.trace("searching for term: %s", term, force_log=force_log)
        pattern = _build_sequence_pattern(terms=[term], boundary=boundary)
        p = re.compile(pattern, flags=flags)
        positions = [ (m.start(), m.end()) for m in p.finditer(source_data) ]
        logger.trace("   found: %s matches", len(positions), force_log=force_log)
        result = _processOccurrencies(p, source_data=source_data,
                                        context_length=context_length,
                                        ignore_case=ignore_case,
                                    )
        occurrencies_list.extend(result)


    sorted_occurrencies = sort_occurrencies(occurrencies_list, source_data)

    return sorted_occurrencies



# ======================================================
# ======================================================
def find_variables(value: str):
    # import re
    pattern = r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}"

    return [
        (match.start(), match.end(), match.group(1))
        for match in re.finditer(pattern, value)
    ]
