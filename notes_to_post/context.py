import math
import re
from collections import Counter


def terms(text):
    return re.findall(r'[^\W_]{3,}', text.lower(), flags=re.UNICODE)


def align(notes, source, budget=28000):
    query = Counter(terms(notes['subject'] + ' ' + ' '.join(c['text'] for c in notes['concepts'])))
    paragraphs = source.text.split('\n')
    chunks, current = [], ''
    for paragraph in paragraphs:
        for start in range(0, max(len(paragraph),1), 1500):
            piece = paragraph[start:start+1500]
            if len(current) + len(piece) > 1800:
                chunks.append(current)
                current = ''
            current += piece + '\n'
    if current:
        chunks.append(current)
    counts = [Counter(terms(c)) for c in chunks]
    ranked = []
    for i, count in enumerate(counts):
        score = sum(min(count[t],3)*math.log(1+len(chunks)/(1+sum(t in x for x in counts))) for t in query if t in count)
        if score:
            ranked.append((score,i))
    chosen, size = [], 0
    for _, i in sorted(ranked,reverse=True):
        if size+len(chunks[i]) <= budget:
            chosen.append(i)
            size += len(chunks[i])
    return {'notes':notes,'source':{'url':source.url,'title':source.title,'author':source.author,'status':source.status},
            'relevant_excerpts':[{'chunk':i,'text':chunks[i]} for i in sorted(chosen)]}
