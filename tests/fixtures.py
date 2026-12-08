"""Synthetic local test data. Never copied to content/posts or the public docs tree."""
from copy import deepcopy

DIAGRAM = {'id':'d1','description':'A process has two components','caption':'Components and their connections.','alt':'Process connected to Input and Output','direction':'TB','nodes':[{'id':'p','label':'Process'},{'id':'i','label':'Input'},{'id':'o','label':'Output'}],'edges':[{'source':'p','target':'i','label':'','directed':False},{'source':'p','target':'o','label':'','directed':False}],'reliable':True}
NOTES = {'subject':'Studying processes','language':'en','readable':True,'extracted_text':'Process combines inputs and outputs. Define success before choosing an implementation.','concepts':[{'id':'c1','text':'Define success before implementation','parent':''}], 'relationships':['Process has input and output'],'diagrams':[DIAGRAM],'mathematics':[],'ambiguities':[],'uncertainties':[],'private_information':[]}
POST = {'title':'Understanding a process','language':'en','tags':['systems','study'],'overview':'Start with a clear purpose. Then connect the parts that make it work.','sections':[{'heading':'Begin with a useful question','markdown':'A process connects an **input** to an **output**. Define what success looks like before deciding how to implement the transformation.\n\n- Identify the input.\n- Describe the expected output.\n- Check whether the connection preserves the intended meaning.','note_ids':['c1'],'diagram_ids':['d1']}],'corrections':[],'privacy_safe':True}

def record(identity='a'*64):
    from notes_to_post.site_builder import slugify
    return {'identity':identity,'slug':slugify(POST['title'],identity),'date':'2026-12-08','post':deepcopy(POST),'diagrams':[deepcopy(DIAGRAM)],'source':{'url':'https://example.com/material','title':'Original learning material','author':'','status':'processed'}}
