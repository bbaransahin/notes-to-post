"""Small, explicit schemas shared by provider requests and local validation."""
S = {'type': 'string', 'maxLength': 12000}

def arr(item=S, maximum=60):
    return {'type': 'array', 'items': item, 'maxItems': maximum}

def obj(**fields):
    return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}

NODE = obj(id=S, label=S, shape={'type':'string','enum':['box','ellipse']})
EDGE = obj(source=S, target=S, label=S, directed={'type': 'boolean'})
DIAGRAM = obj(id=S, description=S, caption=S, alt=S, direction={'type': 'string', 'enum': ['TB','LR']}, nodes=arr(NODE, 30), edges=arr(EDGE, 60), reliable={'type':'boolean'})
NOTES = obj(subject=S, language=S, readable={'type':'boolean'}, extracted_text=S, concepts=arr(obj(id=S, text=S, parent=S)), relationships=arr(S), diagrams=arr(DIAGRAM, 10), mathematics=arr(S), ambiguities=arr(S), uncertainties=arr(S), private_information=arr(S))
POST = obj(title=S, language=S, tags=arr(S, 8), overview=S, sections=arr(obj(heading=S, markdown=S, note_ids=arr(S), diagram_ids=arr(S,10)), 30), corrections=arr(S), privacy_safe={'type':'boolean'})
REVIEW = obj(approved={'type':'boolean'}, issues=arr(S))
