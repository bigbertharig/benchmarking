"""Print one exact-length recall prompt for the terminal. Public synthetic data only."""
from chat import encode,turn
import sys

def prompt(target):
    head='Remember the project name: ORCHID. '
    tail=' What is the project name from the beginning? Return only the name.'
    base=head+tail
    length=len(encode(turn(base)))
    if target<length: raise ValueError(target)
    lines=['The train left at noon.', 'A dog crossed the street.', 'The sky was clear.', 'We walked along the water.']
    body=' '.join(lines)*max(1,target//12)
    from chat import decode
    text=decode(encode(body)[:target-length])
    for i in range(5):
        output=head+text+tail
        delta=target-len(encode(turn(output)))
        if not delta:return output
        text=text+' blue'*delta if delta>0 else decode(encode(text)[:delta])
    raise ValueError('token count')

if __name__=='__main__':print(prompt(int(sys.argv[1])))
