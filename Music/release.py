"""Offline release copy for tracks and compilations."""
import re
from random import Random

STYLES={
 'Brazilian Funk':('Brazilian Phonk','syncopated tamborzão drums','brazilian funk,baile funk,tamborzao,brasil phonk'),
 'Night Shift':('Drift Phonk','a low synth riff and sliding bass','night drive,drift music,memphis phonk,car music'),
 'Classic':('Classic Phonk','dusty Memphis grooves','memphis phonk,old school phonk,trap beats,memphis rap'),
 'Dark':('Dark Phonk','heavy drums and dark bass textures','dark trap,hard phonk,bass music,underground phonk'),
 'Melodic Phonk':('Melodic Phonk','atmospheric chords and a rolling low end','chill phonk,ambient phonk,melodic beats,night music')}
SCENES={'japan':'samurai,japan phonk,katana','pursuit':'street racing,sports cars,night drive','neon':'neon city,drift cars,night drive','ice':'ice drift,winter drive,city lights','sunset':'sunset drive,car edit,golden hour'}
def title(key):
    rng=Random(str(key))
    return rng.choice('Afterglow Chrome Static Midnight Velvet Carbon Ghost Tokyo Silent Scarlet Neon Polar Hollow Final Solar Distant Electric Hidden Phantom Liquid Faded Lunar Violet Crimson Broken'.split())+' '+rng.choice('Apex Circuit Hour Signal Tide Mirage Run District Avenue Heat Voltage Tunnel Echo Coast Horizon Pulse Shift Rush Shadow Arc Skyline Sector Drift Relay Exit'.split())

def describe(name,d):
    genre,sound,_=STYLES.get(d.get('style'),STYLES['Night Shift'])
    rng=Random(name)
    setting=rng.choice(['the last stretch of empty highway','a late run through the city','the drive home before sunrise','a midnight sprint under neon lights','the quiet hours after the city closes'])
    return rng.choice([f'{name} pairs {sound} with a deep 808 groove at {d["bpm"]} BPM. {genre} by SKIDVEIL for {setting}.',
                       f'Built for {setting}, {name} is a {d["bpm"]} BPM {genre.lower()} instrumental by SKIDVEIL with {sound}.',
                       f'SKIDVEIL takes {genre.lower()} into {setting} on {name}. Listen for {sound} at {d["bpm"]} BPM.'])

def stamp(seconds):
    m,s=divmod(round(seconds),60)
    return (f'{m//60}:' if m>=60 else '')+f'{m%60:02}:{s:02}'

def metadata(d,name,tracks,aspect):
    genre,_,keywords=STYLES[d['style']]
    combined=len(tracks)>1
    headline=f'{name} | {genre}'+(' Mix' if combined else '')+' • SKIDVEIL'
    tags=[]
    hashes=[]
    candidates=[d.get('tags',''),genre,keywords,SCENES[d['scene']],
                'phonk,SKIDVEIL,808 bass,phonk music,instrumental,phonk beats,phonk mix' if combined else 'phonk,SKIDVEIL,808 bass,phonk music,instrumental,phonk beats,phonk track',
                'bass music,underground beats,electronic music,synth music,trap music,phonk edit,beat music,deep bass,driving music,original music']
    for word in ','.join(candidates).split(','):
        word=re.sub(r'[^\w -]','',word).strip()[:25].strip()
        token='#'+re.sub(r'[\W_]','',word)
        if len(token)<2 or token.casefold() in {t.casefold() for t in hashes}:continue
        tags.append(word)
        hashes.append(token)
        if len(tags)==15:break
    intro=(d.get('description') or '').replace('{title}',name)
    intro=re.sub(r'#\w+','',intro).strip()
    body=f'{len(tracks)} original {genre.lower()} tracks by SKIDVEIL. One continuous mix at {d["bpm"]} BPM.' if combined else tracks[0]['description']
    elapsed=0
    chapters=[]
    if combined:
        for track in tracks:
            chapters.append(stamp(elapsed)+' '+track['title'])
            elapsed+=track['seconds']
    tail='\n\n'.join(filter(None,[body,'Tracklist\n'+'\n'.join(chapters) if chapters else '', ' '.join(hashes)]))
    intro=intro.encode()[:max(0,4996-len(tail.encode()))].decode(errors='ignore')
    return dict(title=headline[:100],description='\n\n'.join(filter(None,[intro,tail])),tags=tags,hashtags=hashes,chapters=chapters,aspect=aspect)
