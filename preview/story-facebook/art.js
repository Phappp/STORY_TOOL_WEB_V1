const marks = {
  calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M3 10h18M8 3v4m8-4v4M8 14h1m3 0h1m3 0h1M8 17h1m3 0h1',
  pages:'M5 21V4m0 1c6-6 9 4 16-1v11c-7 5-10-5-16 1',
  stack:'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
  history:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l4 2',
  link:'M9 15l6-6M8 10l-3 3a4.2 4.2 0 0 0 6 6l3-3M10 8l3-3a4.2 4.2 0 0 1 6 6l-3 3',
  add:'M5 12h14M12 5v14', left:'m15 6-6 6 6 6', right:'m9 6 6 6-6 6',
  menu:'M4 6h16M4 12h16M4 18h16', close:'M6 6l12 12M18 6 6 18',
  check:'m5 12 4 4 10-10', down:'m6 9 6 6 6-6',
  panel:'M4 4h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V5q0-1 1-1M10 4v16',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  warning:'M11 4q1-2 2 0l9 15q.5 1-1 1H3q-1.5 0-1-1zM12 10v3m0 3v.1',
  edit:'M4 20l5-1L21 7l-4-4L5 15zM14 6l4 4',
  image:'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2M3 17l6-6 4 4 3-3 5 5M15 8h.1',
  reel:'M3 9h18M3 6q0-3 3-3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3zM7 3l4 6m2-6 4 6M10 13v5l5-2.5z',
  text:'M4 6h16M4 12h16M4 18h10',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6',
  reset:'M20 10a8 8 0 1 0 0 5M20 4v6h-6',
  folder:'M3 6q0-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2zM4 10h16',
  send:'M3 10 21 3l-7 18-3-8zM11 13 21 3',
  bell:'M5 17h14l-1-3v-4a6 6 0 0 0-12 0v4zM10 20q2 2 4 0'
};
function icon(name) {
  return '<svg class="ic" aria-hidden="true" viewBox="0 0 24 24"><path d="'+marks[name]+'"/></svg>';
}

// Small original travel prints used as stand-ins for story media.
let printId=0;
function printArt(index) {
  const i=index%6, id='paint'+(++printId);
  const [sky,light,far,near,ink]=[
    ['#437577','#ffc48e','#b47250','#80493b','#203738'],
    ['#c05f4a','#ffce8a','#ae553a','#70362e','#321e25'],
    ['#79b4bd','#f7e5b5','#509397','#28636a','#143a42'],
    ['#8f86ad','#ffcda2','#a27286','#624865','#29283f'],
    ['#eb9956','#ffdb83','#d96e2d','#922f25','#492728'],
    ['#507095','#f0ab93','#816381','#394b70','#152f45']
  ][i];
  const trees = [8,26,102,114].map((x,k)=>'<path fill="'+ink+'" transform="translate('+x+' '+(27+k%3*9)+')" d="M0 0l-10 23h6l-10 15h12v20h4V38h12L4 23h6Z"/>').join('');
  const scene=[
    '<path fill="'+near+'" d="M0 95V59h38v36M21 72V40h21v40M80 82V48h40v32M52 88V32h10v56"/><path fill="'+ink+'" d="M0 65l38 10v45H0M120 54 82 70v50h38M38 47l19-18 20 18zM49 47h16v33H49zM29 98l31-20 33 20z"/><path stroke="'+light+'" stroke-width="5" stroke-dasharray="5 5" d="M3 78h28m60 1h32M3 88h28"/>',
    '<path fill="'+ink+'" d="M0 86h120v34H0M5 0h5v90H5M100 0h5v90h-5M0 22h120v4H0"/><ellipse cx="62" cy="94" rx="38" ry="7" fill="'+near+'"/><path fill="none" stroke="'+light+'" stroke-width="5" d="M81 68q25 1 1 14M60 55q-8-6 0-15"/><path fill="'+light+'" d="M37 66h48q-2 27-15 27H51Q39 92 37 66"/><ellipse cx="61" cy="66" rx="24" ry="5" fill="'+ink+'"/>',
    '<path fill="'+ink+'" d="M0 69q18-85 35 0M76 70q22-113 44-8v13Z"/><path fill="'+near+'" d="M0 69h120v51H0Z"/><path fill="'+light+'" d="M44 92h37L67 83h-9zM64 46v35H41zM67 54v26h16Z"/><path stroke="'+sky+'" stroke-width="2" d="M6 85h28m-6 16h41m11-25h26m-46 35h43"/>',
    trees+'<path fill="'+light+'" d="M60 78q35 8 4 16t25 26H32q-24-15 12-22t16-20"/>',
    '<path fill="'+ink+'" d="M0 80h120v40H0M0 9h120v4H0"/>'+[15,38,68,98].map((x,k)=>'<g transform="translate('+x+' '+(22+k%2*18)+')"><path stroke="'+ink+'" d="M0-34v30"/><ellipse rx="11" ry="14" fill="'+near+'"/><ellipse rx="6" ry="13" fill="'+light+'"/><path stroke="'+near+'" d="M0 14v10"/></g>').join('')+'<path fill="'+light+'" d="M25 84h68q-35 51-68 0"/>',
    trees+'<path fill="'+ink+'" d="M0 105 60 82l60 13v25H0Z"/><path fill="'+near+'" d="M36 96V70l24-22 24 22v26Z"/><path fill="'+ink+'" d="M24 73 60 41l36 32H84L60 52 36 73Z"/><path fill="'+light+'" d="M48 76h9v9h-9zm17 0h9v9h-9z"/>'
  ][i];
  return `<svg viewBox="0 0 120 120" preserveAspectRatio="xMidYMid slice" aria-hidden="true" class="print">
  <defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${sky}"/><stop offset=".58" stop-color="${light}"/></linearGradient></defs>
  <path fill="url(#${id})" d="M0 0h120v120H0Z"/><circle cx="80" cy="34" r="16" fill="#fff0bc"/>
  <path fill="${far}" d="M0 67 29 43 55 64 92 42 120 55v65H0Z"/><path fill="${near}" d="M0 82 16 63 51 79 90 60 120 75v45H0Z"/>
  ${scene}</svg>`;
}
